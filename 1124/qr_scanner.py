"""OpenCV QR-code camera and image experiment."""
from pathlib import Path
import sys

import cv2
import numpy as np
import zxingcpp
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QHBoxLayout, QLabel, QListWidget, QMainWindow,
    QMessageBox, QPushButton, QSlider, QSplitter, QTextEdit, QVBoxLayout, QWidget,
)


HERE = Path(__file__).resolve().parent


def read_image(path):
    data = np.frombuffer(path.read_bytes(), np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    if image is None:
        raise ValueError("无法读取该图片。")
    return image


def qr_candidates(image, detector):
    found, payloads, corners, _ = detector.detectAndDecodeMulti(image)
    if not found:
        text, points, _ = detector.detectAndDecode(image)
        payloads = (text,) if points is not None else ()
        corners = points
    if corners is None:
        return []
    return list(zip(payloads, np.asarray(corners, np.float32).reshape(-1, 4, 2)))


def same_qr(first, second):
    first, second = cv2.convexHull(first), cv2.convexHull(second)
    minimum = min(cv2.contourArea(first), cv2.contourArea(second))
    overlap, _ = cv2.intersectConvexConvex(first, second)
    return minimum > 0 and overlap / minimum > 0.65


def zxing_candidates(image):
    results = zxingcpp.read_barcodes(
        image, formats=zxingcpp.BarcodeFormat.QRCode,
        try_rotate=True, try_invert=True, try_downscale=True,
    )
    candidates = []
    for result in results:
        if not result.valid:
            continue
        position = result.position
        corners = (position.top_left, position.top_right,
                   position.bottom_right, position.bottom_left)
        candidates.append((result.text, np.array([(p.x, p.y) for p in corners], np.float32)))
    return candidates


def decode_qr(image, detector, *, enhanced=False):
    """Merge spatial detections so identical payloads at different positions survive."""
    candidates = qr_candidates(image, detector)
    if enhanced:
        candidates.extend(zxing_candidates(image))
        secondary = cv2.QRCodeDetectorAruco()
        candidates.extend(qr_candidates(image, secondary))
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        gray = cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(gray)
        rows, cols = gray.shape
        # Overlapping crops separate neighbouring codes and enlarge small ones.
        height, width = round(rows * .65), round(cols * .65)
        for y, x in ((0, 0), (0, cols - width),
                     (rows - height, 0), (rows - height, cols - width)):
            crop = cv2.resize(gray[y:y + height, x:x + width], None,
                              fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            for text, polygon in qr_candidates(crop, secondary):
                candidates.append((text, polygon / 2 + np.array([x, y], np.float32)))

    merged = []
    for text, polygon in candidates:
        existing = next((index for index, (_, old) in enumerate(merged)
                         if same_qr(old, polygon)), None)
        if existing is None:
            merged.append((text, polygon))
        elif text and not merged[existing][0]:
            merged[existing] = (text, polygon)

    annotated, results = image.copy(), []
    for text, polygon in merged:
        if not text and enhanced:
            # A local perspective correction can recover a located, undecoded code.
            side = 320
            square = np.array([[0, 0], [side - 1, 0], [side - 1, side - 1],
                               [0, side - 1]], np.float32)
            matrix = cv2.getPerspectiveTransform(polygon, square)
            patch = cv2.warpPerspective(image, matrix, (side, side), borderValue=(255, 255, 255))
            patch = cv2.copyMakeBorder(patch, 32, 32, 32, 32, cv2.BORDER_CONSTANT, value=(255, 255, 255))
            text, _, _ = detector.detectAndDecode(patch)
            if not text:
                recovered = zxing_candidates(patch)
                if recovered:
                    text = recovered[0][0]
        decoded = bool(text)
        color = (100, 220, 140) if decoded else (40, 180, 250)
        cv2.polylines(annotated, [np.rint(polygon).astype(np.int32)], True, color, 3, cv2.LINE_AA)
        if decoded:
            results.append(text)
    return annotated, results


class QRScanner(QMainWindow):
    def __init__(self, *, embedded=False):
        super().__init__()
        self.setWindowTitle("OpenCV 实验室 · 二维码识别")
        self.resize(1050, 700)
        self.camera = None
        self.closed = False
        self.detector = cv2.QRCodeDetector()
        self.frame = None
        self.history = {}
        self.timer = QTimer(self)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.scan_camera)

        main = QWidget(self)
        self.setCentralWidget(main)
        layout = QVBoxLayout(main)
        buttons = QHBoxLayout()
        self.camera_button = QPushButton("重新打开摄像头")
        self.camera_button.clicked.connect(self.start_camera)
        self.pause_button = QPushButton("暂停扫码")
        self.pause_button.clicked.connect(self.toggle_pause)
        import_button = QPushButton("导入二维码图片")
        import_button.clicked.connect(self.import_image)
        clear_button = QPushButton("清空结果")
        clear_button.clicked.connect(self.clear_results)
        for button in (self.camera_button, self.pause_button, import_button, clear_button):
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.enhanced = QCheckBox("增强多码识别")
        self.enhanced.setChecked(True)
        self.enhanced.setToolTip("OpenCV 与 ZXing 联合解码，结合分区放大、对比度增强和透视矫正。绿色表示成功，黄色表示仅找到位置。")
        layout.addWidget(self.enhanced)
        exposure_controls = QHBoxLayout()
        self.manual_exposure = QCheckBox("手机屏幕 · 手动曝光")
        self.manual_exposure.setEnabled(False)
        self.manual_exposure.toggled.connect(self.apply_exposure)
        exposure_controls.addWidget(self.manual_exposure)
        exposure_controls.addWidget(QLabel("更暗"))
        self.exposure = QSlider(Qt.Orientation.Horizontal)
        self.exposure.setRange(-13, -1)
        self.exposure.setValue(-6)
        self.exposure.setEnabled(False)
        self.exposure.setToolTip("往左减小曝光时间，往右增加曝光时间。")
        self.exposure.valueChanged.connect(self.apply_exposure)
        exposure_controls.addWidget(self.exposure, 1)
        exposure_controls.addWidget(QLabel("更亮"))
        self.exposure_status = QLabel("自动曝光")
        exposure_controls.addWidget(self.exposure_status)
        self.auto_button = QPushButton("恢复自动曝光")
        self.auto_button.clicked.connect(self.reset_camera_exposure)
        self.auto_button.setEnabled(False)
        exposure_controls.addWidget(self.auto_button)
        layout.addLayout(exposure_controls)

        splitter = QSplitter(Qt.Orientation.Horizontal, main)
        layout.addWidget(splitter, 1)
        self.preview = QLabel("正在打开摄像头…")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(320, 240)
        self.preview.setStyleSheet("background: #171b24; border-radius: 8px;")
        splitter.addWidget(self.preview)
        details = QWidget(splitter)
        result_layout = QVBoxLayout(details)
        result_layout.addWidget(QLabel("识别记录"))
        self.result_list = QListWidget()
        self.result_list.currentRowChanged.connect(self.select_result)
        result_layout.addWidget(self.result_list, 1)
        result_layout.addWidget(QLabel("完整内容"))
        self.payload = QTextEdit()
        self.payload.setReadOnly(True)
        self.payload.setAcceptRichText(False)
        result_layout.addWidget(self.payload, 1)
        copy_button = QPushButton("复制内容")
        copy_button.clicked.connect(lambda: QApplication.clipboard().setText(self.payload.toPlainText()))
        result_layout.addWidget(copy_button)
        splitter.addWidget(details)
        splitter.setSizes([700, 350])
        style = HERE.parent / "1117" / "viewer_dark.qss"
        if style.is_file():
            self.setStyleSheet(style.read_text(encoding="utf-8"))
        if not embedded:
            QTimer.singleShot(0, self.start_camera)

    def open_device(self):
        return cv2.VideoCapture(0, cv2.CAP_DSHOW)

    def start_camera(self):
        if self.closed:
            return
        self.release_camera()
        self.manual_exposure.setChecked(False)
        self.camera = self.open_device()
        if not self.camera.isOpened():
            self.release_camera()
            self.statusBar().showMessage("摄像头未打开。可关闭占用摄像头的程序后重试，或导入图片。")
            return
        self.pause_button.setEnabled(True)
        self.pause_button.setText("暂停扫码")
        self.auto_button.setEnabled(True)
        self.manual_exposure.setEnabled(True)
        self.apply_exposure()
        self.timer.start()
        self.statusBar().showMessage("请将二维码对准摄像头")

    def apply_exposure(self):
        manual = self.camera is not None and self.manual_exposure.isChecked()
        self.exposure.setEnabled(manual)
        if self.camera is None:
            return
        if not manual:
            restored = self.restore_exposure()
            self.exposure_status.setText("自动曝光" if restored else "设备未接受自动曝光")
            return
        auto_ok = self.camera.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0)
        requested = self.exposure.value()
        exposure_ok = self.camera.set(cv2.CAP_PROP_EXPOSURE, requested)
        actual = self.camera.get(cv2.CAP_PROP_EXPOSURE)
        if auto_ok and exposure_ok and abs(actual - requested) < 0.6:
            self.exposure_status.setText(f"曝光 {actual:g}")
        else:
            self.exposure_status.setText("摄像头未确认该设置")
        self.exposure_status.setToolTip(
            f"请求 {requested}，设备返回 {actual:g}。若画面无变化，可调低手机屏幕亮度。"
        )

    def restore_exposure(self):
        # DirectShow uses 1 for automatic, 0 for manual. Its getter may return
        # -1 when the auto flag cannot be queried, so never restore that value.
        return self.camera is not None and self.camera.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)

    def reset_camera_exposure(self):
        if self.manual_exposure.isChecked():
            self.manual_exposure.setChecked(False)
        else:
            self.apply_exposure()

    def toggle_pause(self):
        if self.camera is None:
            return
        if self.timer.isActive():
            self.timer.stop()
            self.pause_button.setText("继续扫码")
            self.statusBar().showMessage("扫码已暂停")
        else:
            self.timer.start()
            self.pause_button.setText("暂停扫码")

    def scan_camera(self):
        ok, frame = self.camera.read()
        if not ok:
            self.release_camera()
            self.statusBar().showMessage("摄像头画面中断，请重新打开。")
            return
        self.process_image(frame)

    def process_image(self, image):
        try:
            frame, results = decode_qr(image, self.detector, enhanced=self.enhanced.isChecked())
        except (cv2.error, UnicodeDecodeError) as error:
            self.statusBar().showMessage(f"二维码解码失败：{error}")
            return
        self.frame = frame
        self.show_frame()
        for text in results:
            if text not in self.history:
                title = " ".join(text.split())
                self.history[text] = title[:70]
                self.result_list.addItem(title[:70] or "空白字符内容")
                if self.result_list.currentRow()<0 or not getattr(self, "keep_selection", False):
                    self.result_list.setCurrentRow(self.result_list.count() - 1)
        self.statusBar().showMessage(
            f"本帧识别 {len(results)} 个二维码 · 累计 {len(self.history)} 条不同内容"
            if results else "尚未解码，请让二维码完整、清晰地出现在画面中"
        )

    def import_image(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "导入二维码图片", str(HERE), "图片 (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if not filename:
            return
        try:
            image = read_image(Path(filename))
        except (OSError, ValueError, cv2.error) as error:
            QMessageBox.warning(self, "图片打开失败", str(error))
            return
        self.release_camera()
        self.clear_results()
        self.process_image(image)

    def select_result(self, row):
        texts = list(self.history)
        self.payload.setPlainText(texts[row] if 0 <= row < len(texts) else "")

    def clear_results(self):
        self.history.clear()
        self.result_list.clear()
        self.payload.clear()

    def show_frame(self):
        if self.frame is None:
            return
        rgb = cv2.cvtColor(self.frame, cv2.COLOR_BGR2RGB)
        image = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0],
                       QImage.Format.Format_RGB888)
        self.preview.setPixmap(QPixmap.fromImage(image).scaled(
            self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        ))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "frame"):
            self.show_frame()

    def release_camera(self):
        self.timer.stop()
        if self.camera is not None:
            self.restore_exposure()
            self.camera.release()
            self.camera = None
        self.auto_button.setEnabled(False)
        self.manual_exposure.setEnabled(False)
        self.exposure.setEnabled(False)
        self.pause_button.setEnabled(False)

    def closeEvent(self, event):
        self.closed = True
        self.release_camera()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    window = QRScanner()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
