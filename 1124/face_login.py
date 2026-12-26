"""Camera-based owner enrollment and verification for the classroom viewer."""
from pathlib import Path
import secrets
import sys
from tempfile import NamedTemporaryFile
from time import monotonic

import cv2
import numpy as np
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QImage, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
    QProgressBar, QPushButton, QVBoxLayout,
)
from expression_actions import ExpressionChallenge, ExpressionLandmarks


HERE = Path(__file__).resolve().parent
PROFILE = HERE / "private" / "owner.npy"
MATCH_THRESHOLD = 0.50
ENROLL_SAMPLES = 12
ACTION_SECONDS = 12
TURN_DISTANCE = 0.11


def face_region(shape):
    rows, cols = shape[:2]
    center = (cols // 2, round(rows * 0.48))
    axes = (round(cols * 0.26), round(rows * 0.42))
    return center, axes


def region_mask(frame):
    mask = np.zeros(frame.shape[:2], np.uint8)
    center, axes = face_region(frame.shape)
    cv2.ellipse(mask, center, axes, 0, 0, 360, 255, -1)
    return mask


class LiveChallenge:
    """Random head-turn challenge using face-relative landmark motion."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.baseline = None
        self.sequence = []
        self.step = 0
        self.hold_since = None
        self.deadline = 0
        self.calibration = []
        self.calibration_since = None
        self.smoothed = None
        self.progress = 0
        self.detail = "等待正面基准"

    @staticmethod
    def geometry(face):
        eyes = np.asarray(face[4:8], dtype=float).reshape(2, 2)
        eyes = eyes[np.argsort(eyes[:, 0])]
        vector = eyes[1] - eyes[0]
        distance = float(np.linalg.norm(vector))
        if distance < 20:
            return None
        direction = vector / distance
        center = eyes.mean(axis=0)
        nose = np.asarray(face[8:10], dtype=float)
        # Negative sign matches the mirrored preview shown to the user.
        offset = -float((nose - center) @ direction) / distance
        roll = float(np.degrees(np.arctan2(vector[1], vector[0])))
        return offset, roll, distance

    def update(self, face, now):
        geometry = self.geometry(face)
        if geometry is None:
            self.reset()
            return False, "请正对镜头，保持眼睛清晰可见"
        offset, roll, distance = geometry
        if self.baseline is None:
            if abs(offset) > 0.25 or abs(roll) > 15:
                self.calibration.clear()
                self.calibration_since = None
                return False, "请正面看镜头，头部尽量竖直"
            if self.calibration and abs(offset - self.calibration[-1][0]) > 0.06:
                self.calibration.clear()
                self.calibration_since = None
            if self.calibration_since is None:
                self.calibration_since = now
            self.calibration.append(geometry)
            self.progress = min(100, int((now - self.calibration_since) / 0.8 * 100))
            self.detail = f"正在采集正面基准 · {self.progress}%"
            if self.progress < 100 or len(self.calibration) < 4:
                return False, "正面保持约一秒，建立你自己的动作基准"
            self.baseline = tuple(np.median(self.calibration, axis=0))
            self.smoothed = offset
            turns = [-1, 1]
            secrets.SystemRandom().shuffle(turns)
            self.sequence = [0, turns[0], 0, turns[1], 0]
            self.deadline = now + ACTION_SECONDS

        initial_offset, initial_roll, initial_distance = self.baseline
        if now > self.deadline:
            self.reset()
            return False, "动作超时，请正面看镜头重新开始"
        if abs(roll - initial_roll) > 18 or not 0.65 < distance / initial_distance < 1.35:
            self.hold_since = None
            return False, "请保持头部竖直，距离稳定，缓慢转头"

        target = self.sequence[self.step]
        self.smoothed = 0.55 * offset + 0.45 * self.smoothed
        delta = self.smoothed - initial_offset
        reached = abs(delta) < 0.06 if target == 0 else delta * target > TURN_DISTANCE
        self.progress = min(100, round(max(0, delta * target) / TURN_DISTANCE * 100)) if target else (
            max(0, round((1 - abs(delta) / 0.06) * 100))
        )
        self.detail = f"转头偏移 {delta:+.2f} · 动作目标 {TURN_DISTANCE:.2f} · 幅度 {self.progress}%"
        if reached:
            if self.hold_since is None:
                self.hold_since = now
            self.detail = f"动作已到位 · 停稳 {min(100, round((now - self.hold_since) / 0.45 * 100))}%"
            if now - self.hold_since >= 0.45:
                self.step += 1
                self.hold_since = None
                self.deadline = now + ACTION_SECONDS
                if self.step == len(self.sequence):
                    self.reset()
                    return True, "身份与随机动作验证通过"
        else:
            self.hold_since = None
        target = self.sequence[self.step]
        instruction = {0: "正对镜头并停稳", -1: "缓慢转头，让鼻尖朝画面左侧 ←",
                       1: "缓慢转头，让鼻尖朝画面右侧 →"}[target]
        return False, f"活体验证 {self.step + 1}/{len(self.sequence)} · {instruction}"

    def pause(self):
        self.hold_since = None
        self.calibration.clear()
        self.calibration_since = None


class FaceEngine:
    def __init__(self):
        self.detector = cv2.FaceDetectorYN.create(
            "onnx", np.frombuffer((HERE / "models" / "yunet.onnx").read_bytes(), np.uint8),
            np.empty(0, np.uint8), (640, 480), 0.9
        )
        self.recognizer = cv2.FaceRecognizerSF.create(
            "onnx", np.frombuffer((HERE / "models" / "sface.onnx").read_bytes(), np.uint8),
            np.empty(0, np.uint8)
        )
        self.expressions = ExpressionLandmarks(HERE / "models" / "landmark106.onnx")

    def extract(self, frame):
        center, axes = face_region(frame.shape)
        x0, y0 = center[0] - axes[0], center[1] - axes[1]
        masked = cv2.bitwise_and(frame, frame, mask=region_mask(frame))
        crop = masked[y0:center[1] + axes[1], x0:center[0] + axes[0]]
        self.detector.setInputSize((crop.shape[1], crop.shape[0]))
        _, faces = self.detector.detect(crop)
        if faces is None or len(faces) != 1:
            return None, "请将自己的脸放入椭圆框，框内只保留一张脸"
        face = faces[0].copy()
        offset = np.array([x0, y0])
        global_points = face[4:14].reshape(5, 2) + offset
        relative = (global_points - center) / axes
        if np.any(np.sum(relative ** 2, axis=1) > 0.90):
            return None, "请把眼睛、鼻子和嘴都放在椭圆框内"
        if min(face[2:4]) < 100:
            return None, "请靠近摄像头"
        aligned = self.recognizer.alignCrop(crop, face)
        if cv2.Laplacian(cv2.cvtColor(aligned, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var() < 30:
            return None, "请保持稳定并改善光线"
        feature = self.recognizer.feature(aligned).ravel().copy()
        norm = np.linalg.norm(feature)
        if not np.isfinite(feature).all() or norm < 1e-8:
            return None, "无法提取人脸特征"
        landmarks = self.expressions.detect(crop, face) + offset
        if not np.isfinite(landmarks).all():
            return None, "眼嘴关键点不清晰，请正对镜头"
        face[:2] += offset
        face[4:14] = global_points.ravel()
        return (feature / norm, face, landmarks), "请正对镜头，轻微改变角度"


class FaceLogin(QDialog):
    def __init__(self, *, integrated=False, owner=None):
        super().__init__()
        self.setWindowTitle("人脸验证 · 3D 打印查看器")
        self.setMinimumSize(820, 460)
        self.light_fullscreen = False
        self.normal_geometry = None
        self.camera = None
        self.samples = []
        self.collecting = False
        self.verifying = False
        self.closed = False
        self.matches = 0
        self.last_sample = 0
        self.integrated = integrated
        self.owner = owner
        self.reenroll_pending = False
        self.reenroll_authorized = False
        self.challenge = ExpressionChallenge()
        self.last_match = None
        self.light_step = None
        self.light_colors = []
        self.light_means = []
        self.engine = FaceEngine()
        if not integrated and PROFILE.exists():
            profile = np.load(PROFILE, allow_pickle=False)
            if profile.shape != (128,) or not np.isfinite(profile).all():
                raise ValueError("本机人脸档案损坏，请恢复 private/owner.npy。")
            if abs(np.linalg.norm(profile) - 1) > 0.01:
                raise ValueError("本机人脸档案无效。")
            self.owner = profile
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)
        outer.addStretch()
        center = QHBoxLayout()
        outer.addLayout(center)
        center.addStretch()
        card = QFrame(self)
        card.setObjectName("loginCard")
        content = QHBoxLayout(card)
        content.setContentsMargins(14, 14, 14, 14)
        content.setSpacing(16)
        center.addWidget(card)
        center.addStretch()
        outer.addStretch()
        camera_layout = QVBoxLayout()
        camera_layout.setSpacing(10)
        content.addLayout(camera_layout)
        self.status = QLabel("正在打开摄像头…")
        self.status.setWordWrap(True)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setFixedWidth(400)
        self.status.setMinimumHeight(90)
        self.status.setStyleSheet(
            "QLabel { font-size: 19px; font-weight: 600; color: #eff8f4;"
            "background: #293d39; border: 1px solid #588a7b; border-radius: 8px; padding: 10px; }"
        )
        camera_layout.addWidget(self.status)
        self.preview = QLabel()
        self.preview.setFixedSize(400, 300)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        camera_layout.addWidget(self.preview)
        camera_hint = QLabel("请将脸放入椭圆框，框外画面不参与识别")
        camera_hint.setWordWrap(True)
        camera_hint.setFixedWidth(400)
        camera_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        camera_layout.addWidget(camera_hint)
        camera_layout.addStretch()
        controls = QFrame(card)
        controls.setFixedWidth(330)
        layout = QVBoxLayout(controls)
        layout.setContentsMargins(0, 0, 0, 0)
        content.addWidget(controls)
        self.similarity = QLabel(f"相似度 —    通过阈值 {MATCH_THRESHOLD:.2f}")
        self.similarity.setToolTip("SFace 余弦相似度，范围 −1 到 1，数值越高越相似。")
        layout.addWidget(self.similarity)
        self.challenge_mode = QComboBox()
        self.challenge_mode.addItems(("眨眼 + 张嘴", "随机转头"))
        self.challenge_mode.currentIndexChanged.connect(self.change_challenge)
        layout.addWidget(self.challenge_mode)
        self.motion_detail = QLabel("请自然睁眼、闭嘴，点击开始验证")
        self.motion_detail.setWordWrap(True)
        layout.addWidget(self.motion_detail)
        self.motion_progress = QProgressBar()
        self.motion_progress.setRange(0, 100)
        layout.addWidget(self.motion_progress)
        self.auto_exposure_button = QPushButton("恢复摄像头自动曝光")
        self.auto_exposure_button.setEnabled(False)
        self.auto_exposure_button.clicked.connect(self.restore_auto_exposure)
        layout.addWidget(self.auto_exposure_button)
        self.white_light = QCheckBox("白色屏幕补光")
        self.white_light.toggled.connect(self.update_light)
        layout.addWidget(self.white_light)
        self.large_light = QCheckBox("扩大补光面积（全屏，Esc 退出）")
        self.large_light.setChecked(True)
        self.large_light.toggled.connect(self.update_light)
        layout.addWidget(self.large_light)
        self.light_button = QPushButton("彩光实验 · 观察面部响应")
        self.light_button.clicked.connect(self.start_light_experiment)
        layout.addWidget(self.light_button)
        self.light_report = QLabel("彩光实验展示三种柔和光照，可随时停止。")
        self.light_report.setWordWrap(True)
        layout.addWidget(self.light_report)
        self.action = QPushButton("开始验证")
        self.action.setEnabled(False)
        self.action.clicked.connect(self.toggle_verification)
        layout.addWidget(self.action)
        self.enroll = QPushButton("首次录入我的脸" if self.owner is None else "重新录入我的脸")
        self.enroll.setEnabled(False)
        self.enroll.clicked.connect(self.begin_enrollment)
        layout.addWidget(self.enroll)
        note = QLabel("身份比对后按提示完成动作。人脸特征保存在本机 private 文件夹。")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.note, self.controls = note, layout
        self.timer = QTimer(self)
        self.timer.setInterval(140)
        self.timer.timeout.connect(self.scan)
        QTimer.singleShot(0, self.start_camera)

    def change_challenge(self):
        if self.verifying:
            self.toggle_verification()
        self.challenge = ExpressionChallenge() if self.challenge_mode.currentIndex() == 0 else LiveChallenge()
        self.motion_progress.setValue(0)
        self.motion_detail.setText(self.challenge.detail)

    def update_light(self):
        color = self.light_color()
        self.setStyleSheet(
            f"QDialog {{ background-color: {color}; }}"
            "QFrame#loginCard { background-color: #20232c; border: 1px solid #454c5b; border-radius: 12px; }"
            "QLabel { color: #e2e6ee; background: #292d38; padding: 4px; border-radius: 4px; }"
        )
        active = self.white_light.isChecked() or self.light_step is not None
        fullscreen = active and self.large_light.isChecked() and not self.closed
        if fullscreen and not self.light_fullscreen:
            self.normal_geometry = self.saveGeometry()
            self.light_fullscreen = True
            self.showFullScreen()
        elif not fullscreen and self.light_fullscreen:
            self.light_fullscreen = False
            self.showNormal()
            if self.normal_geometry is not None:
                self.restoreGeometry(self.normal_geometry)

    def light_color(self):
        if self.light_step is not None:
            return self.light_colors[self.light_step]
        return "#faf5ee" if self.white_light.isChecked() else "#20232c"

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.light_fullscreen:
            self.large_light.setChecked(False)
            event.accept()
            return
        super().keyPressEvent(event)

    def start_light_experiment(self):
        if self.light_step is not None:
            self.stop_light_experiment()
            return
        if self.camera is None or self.verifying or self.collecting:
            return
        self.light_colors = ["#faf5ee", "#cdeef2", "#f2d6ca"]
        secrets.SystemRandom().shuffle(self.light_colors)
        self.light_means = []
        self.light_step = 0
        self.light_started = monotonic()
        self.action.setEnabled(False)
        self.enroll.setEnabled(False)
        self.light_button.setText("停止彩光实验")
        self.update_light()

    def stop_light_experiment(self):
        self.light_step = None
        self.light_button.setText("彩光实验 · 观察面部响应")
        self.action.setEnabled(self.owner is not None and self.camera is not None)
        self.enroll.setEnabled(self.camera is not None)
        self.update_light()

    def observe_light(self, frame, detected):
        elapsed = monotonic() - self.light_started
        step = int(elapsed / 1.8)
        if step >= len(self.light_colors):
            count = len(self.light_means)
            self.stop_light_experiment()
            self.light_report.setText(f"实验结束，采集到 {count} 个面部颜色样本。可观察光照与摄像头白平衡的变化。")
            return
        if step != self.light_step:
            self.light_step = step
            self.update_light()
        if detected is None:
            self.light_report.setText("彩光实验进行中，请正对摄像头。")
            return
        if elapsed % 1.8 < 0.5:
            return
        _, face, _ = detected
        x, y, w, h = face[:4]
        rows, cols = frame.shape[:2]
        left, right = max(0, int(x + .2*w)), min(cols, int(x + .8*w))
        top, bottom = max(0, int(y + .3*h)), min(rows, int(y + .75*h))
        roi = frame[top:bottom, left:right]
        if roi.size:
            rgb = roi.mean(axis=(0, 1))[::-1]
            self.light_means.append((step, rgb.tolist()))
            self.light_report.setText(f"光照 {step + 1}/3 · 面部均值 R {rgb[0]:.0f}  G {rgb[1]:.0f}  B {rgb[2]:.0f}")

    def open_device(self):
        return cv2.VideoCapture(0, cv2.CAP_DSHOW)

    def start_camera(self):
        if self.closed:
            return
        self.release_camera()
        self.matches = 0
        self.last_match = None
        self.challenge.reset()
        self.camera = self.open_device()
        if not self.camera.isOpened():
            self.release_camera()
            self.action.setText("重试打开摄像头")
            self.action.setEnabled(True)
            self.status.setText("摄像头未打开，请关闭占用它的软件后重试。")
            return
        self.action.setText("开始验证")
        self.auto_exposure_button.setEnabled(True)
        self.restore_auto_exposure()
        self.action.setEnabled(self.owner is not None)
        self.enroll.setEnabled(True)
        self.status.setText("摄像头已打开，点击「开始验证」。" if self.owner is not None
                            else "摄像头已打开，请先录入本人。")
        self.timer.start()

    def restore_auto_exposure(self):
        if self.camera is None:
            return
        if self.camera.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1):
            self.motion_detail.setText("已启用自动曝光，请等待画面适应光线。")
        else:
            self.motion_detail.setText("设备未接受自动曝光设置，请检查摄像头驱动。")

    def toggle_verification(self):
        if self.camera is None:
            self.start_camera()
            return
        self.verifying = not self.verifying
        self.light_button.setEnabled(not self.verifying)
        self.matches = 0
        self.last_match = None
        self.motion_progress.setValue(0)
        self.challenge.reset()
        self.action.setText("停止验证" if self.verifying else "开始验证")
        self.status.setText("请正对摄像头。" if self.verifying else "验证已停止，可点击重新开始。")
        if not self.verifying:
            self.reenroll_pending = False
            self.enroll.setEnabled(True)
            self.similarity.setText(f"相似度 —    通过阈值 {MATCH_THRESHOLD:.2f}")

    def begin_enrollment(self):
        answer = QMessageBox.question(
            self, "录入本人", (
                "先验证当前档案中的本人，再重新采集人脸。新样本保存成功后替换原档案。"
                if self.owner is not None else
                "将当前摄像头中的人脸设为本程序使用者。请确认是你本人在操作。"
            )
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self.owner is not None:
            if not self.verifying:
                self.toggle_verification()
            self.reenroll_pending = True
            self.enroll.setEnabled(False)
            self.status.setText("请先完成现有人脸验证，然后录入新样本。")
            return
        self.collect_enrollment()

    def collect_enrollment(self):
        self.collecting = True
        self.light_button.setEnabled(False)
        self.verifying = False
        self.action.setEnabled(False)
        self.matches = 0
        self.challenge.reset()
        self.samples = []
        self.enroll.setEnabled(False)
        self.status.setText("正在采集新样本，请正对镜头并轻微改变角度。")

    def scan(self):
        ok, frame = self.camera.read()
        if not ok:
            self.matches = 0
            self.release_camera()
            self.action.setEnabled(True)
            self.action.setText("重试打开摄像头")
            self.status.setText("摄像头画面中断，请重新打开。")
            return
        try:
            detected, message = (
                self.engine.extract(frame) if self.verifying or self.collecting or self.light_step is not None else (None, "")
            )
        except cv2.error as error:
            self.release_camera()
            self.status.setText(f"人脸模型运行失败：{error}")
            self.action.setEnabled(True)
            self.action.setText("重试打开摄像头")
            return
        score = None
        if self.light_step is not None:
            self.observe_light(frame, detected)
        if detected is not None:
            feature, face, landmarks = detected
            score = float(feature @ self.owner) if self.verifying and self.owner is not None else None
            matched = score is not None and score >= MATCH_THRESHOLD
            color = (100, 210, 130) if matched else (80, 170, 245)
            x, y, width, height = np.rint(face[:4]).astype(int)
            cv2.rectangle(frame, (x, y), (x + width, y + height), color, 2)
            for point in face[4:14].reshape(5, 2):
                cv2.circle(frame, tuple(np.rint(point).astype(int)), 3, color, -1)
            for index in list(range(33, 43)) + list(range(52, 72)) + list(range(87, 97)):
                point = tuple(np.rint(landmarks[index]).astype(int))
                cv2.circle(frame, point, 1, (230, 220, 80), -1)
        self.similarity.setText(
            f"相似度 {score:.3f}    通过阈值 {MATCH_THRESHOLD:.2f}"
            if score is not None else
            ("相似度 —    请先录入本人" if self.owner is None else
             f"相似度 —    通过阈值 {MATCH_THRESHOLD:.2f}")
        )
        mask = region_mask(frame)
        fill = QColor(self.light_color())
        frame[mask == 0] = (fill.blue(), fill.green(), fill.red())
        center, axes = face_region(frame.shape)
        cv2.ellipse(frame, center, axes, 0, 0, 360, (160, 215, 190), 2, cv2.LINE_AA)
        rgb = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
        image = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0],
                       QImage.Format.Format_RGB888)
        self.preview.setPixmap(QPixmap.fromImage(image).scaled(
            self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        ))
        if not self.verifying and not self.collecting:
            return
        if detected is None:
            self.pause_identity()
            self.status.setText(message)
            return
        if self.collecting:
            if self.samples and float(feature @ self.samples[0]) < MATCH_THRESHOLD:
                self.status.setText("当前人脸与录入起始样本不符，请回到镜头前。")
                return
            if monotonic() - self.last_sample > 0.35:
                self.samples.append(feature)
                self.last_sample = monotonic()
            self.status.setText(f"正在录入 {len(self.samples)}/{ENROLL_SAMPLES}，请轻微转头。")
            if len(self.samples) == ENROLL_SAMPLES:
                owner = np.mean(self.samples, axis=0)
                owner /= np.linalg.norm(owner)
                temporary = None
                try:
                    if not self.integrated:
                        PROFILE.parent.mkdir(parents=True, exist_ok=True)
                    if self.integrated:
                        pass  # Keep enrollment in memory until the challenge succeeds.
                    elif self.reenroll_authorized:
                        with NamedTemporaryFile(dir=PROFILE.parent, delete=False) as output:
                            temporary = Path(output.name)
                            np.save(output, owner, allow_pickle=False)
                        temporary.replace(PROFILE)
                    else:
                        with PROFILE.open("xb") as output:
                            np.save(output, owner, allow_pickle=False)
                except OSError as error:
                    self.collecting = False
                    self.status.setText(f"保存档案失败：{error}")
                    self.enroll.setEnabled(True)
                    self.action.setEnabled(self.owner is not None)
                    return
                finally:
                    if temporary is not None:
                        temporary.unlink(missing_ok=True)
                self.owner = owner
                self.reenroll_pending = self.reenroll_authorized = False
                self.collecting = False
                self.enroll.setText("重新录入我的脸")
                self.enroll.setEnabled(True)
                self.samples.clear()
                self.action.setText("开始验证")
                self.action.setEnabled(True)
                self.light_button.setEnabled(True)
                self.status.setText("录入完成，请点击「开始验证」。")
            return
        if self.owner is None:
            self.status.setText("请点击「首次录入我的脸」。")
            return
        if score is None or not np.isfinite(score) or score < MATCH_THRESHOLD:
            self.pause_identity()
            self.status.setText("相似度不足，请正对摄像头，动作稍小一些。")
            return
        self.matches += 1
        self.last_match = monotonic()
        if self.matches < 5:
            self.status.setText(f"本人验证 {self.matches}/5")
            return
        action_points = landmarks if self.challenge_mode.currentIndex() == 0 else face
        passed, message = self.challenge.update(action_points, monotonic())
        self.status.setText(message)
        self.motion_progress.setValue(self.challenge.progress)
        self.motion_detail.setText(self.challenge.detail)
        if passed:
            if self.reenroll_pending:
                self.reenroll_pending = False
                self.reenroll_authorized = True
                self.collect_enrollment()
            else:
                self.accept()

    def pause_identity(self):
        self.matches = 0
        self.challenge.pause()
        if self.last_match is None or monotonic() - self.last_match > 0.8:
            self.challenge.reset()
            self.motion_progress.setValue(0)
            self.motion_detail.setText("人脸持续丢失或不匹配，重新采集正面基准")

    def release_camera(self):
        self.timer.stop()
        self.verifying = self.collecting = False
        self.reenroll_pending = self.reenroll_authorized = False
        self.matches = 0
        self.samples.clear()
        self.challenge.reset()
        self.last_match = None
        if self.light_step is not None:
            self.stop_light_experiment()
        if self.camera is not None:
            self.camera.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)
            self.camera.release()
            self.camera = None
        self.auto_exposure_button.setEnabled(False)

    def done(self, result):
        self.closed = True
        self.release_camera()
        super().done(result)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    style = HERE.parent / "1117" / "viewer_dark.qss"
    app.setStyleSheet(style.read_text(encoding="utf-8"))
    try:
        login = FaceLogin()
    except Exception as error:
        QMessageBox.critical(None, "人脸验证无法启动", str(error))
        return 1
    if login.exec() != QDialog.DialogCode.Accepted:
        return 0
    # Load the 3D application only after identity verification succeeds.
    sys.path.insert(0, str(HERE.parent / "1117"))
    from image_relief_viewer import ImageReliefViewer
    window = ImageReliefViewer()
    window.show()
    window.viewport.Initialize()
    app.setQuitOnLastWindowClosed(True)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
