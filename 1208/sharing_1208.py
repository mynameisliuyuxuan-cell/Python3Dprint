"""Offline share/import dialogs for numeric recipes."""
from pathlib import Path
import numpy as np
import zxingcpp as zx
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage,QPixmap
from PyQt6.QtWidgets import (QVBoxLayout,QApplication,QDialog,QHBoxLayout,QLabel,QMessageBox,
                             QFileDialog,QSizePolicy,QPushButton)
from access_1208 import panel,label,button,Camera
from recipes_1208 import encode,describe,parse,apply_recipe,TITLES
from qr_scanner import QRScanner,read_image


def make_image(text):
    code=zx.create_barcode(text,zx.BarcodeFormat.QRCode)
    mat=np.asarray(zx.write_barcode_to_image(code,scale=12)).copy()
    h,w=mat.shape
    return QImage(mat.data,w,h,mat.strides[0],QImage.Format.Format_Grayscale8).copy()


class Share(QDialog):
    def __init__(self,parent,text):
        super().__init__(parent)
        layout=panel(self,'分享结构参数','二维码    /    离线分享')
        self.image=make_image(text)
        self.setMinimumWidth(540)
        group=QHBoxLayout()
        group.setSpacing(22)
        layout.addLayout(group)
        view=QLabel()
        # Keep each QR module a whole number of display pixels.
        modules=self.image.width()//12
        view.setPixmap(QPixmap.fromImage(self.image.scaledToWidth(modules*(246//modules))))
        view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        group.addWidget(view)
        info=QVBoxLayout()
        group.addLayout(info,1)
        title,*rows=describe(text).splitlines()
        info.addStretch()
        info.addWidget(label(title,'kicker'))
        for rowtext in rows:
            info.addWidget(label(rowtext,'info'))
        info.addStretch()
        layout.addWidget(label('只含设计参数，不含文件、切片路径或账户信息。'))
        row=QHBoxLayout()
        self.copy=button('复制图片',self.copy_image)
        row.addWidget(self.copy)
        row.addWidget(button('保存二维码 PNG',self.save,'primary'))
        layout.addLayout(row)

    def copy_image(self):
        QApplication.clipboard().setImage(self.image)
        self.copy.setText('已复制')

    def save(self):
        path,_=QFileDialog.getSaveFileName(self,'保存二维码','LayerLab-参数.png','PNG (*.png)')
        if path and not self.image.save(path,'PNG'):
            QMessageBox.warning(self,'保存失败','请选择可写入的位置。')


class Reader(QRScanner):
    def __init__(self):
        super().__init__(embedded=True)
        self.keep_selection=True
        self.setStyleSheet('')
        self.camera_button.setText('打开摄像头')
        self.preview.setStyleSheet('')
        self.preview.setObjectName('view')
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        self.preview.setText('将二维码对准摄像头\n\n也可直接导入二维码图片')
        self.preview.setMinimumSize(240,180)
        self.payload.setMaximumHeight(80)
        self.result_list.setMinimumHeight(50)
        self.result_list.setMinimumWidth(234)
        self.result_list.setMaximumHeight(164)
        self.result_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.payload.hide()
        detail=self.result_list.parentWidget().layout()
        detail.itemAt(2).widget().hide()
        self.copy_btn=detail.itemAt(4).widget()
        self.copy_btn.setEnabled(False)
        self.copy_btn.setText("复制参数文本")
        self.pause_button.setEnabled(False)
        self.statusBar().showMessage('摄像头已关闭   ·   可从本机选择图片')
        self.centralWidget().layout().setContentsMargins(0,0,0,0)
        self.result_list.parentWidget().layout().setContentsMargins(8,0,0,0)
        self.statusBar().setSizeGripEnabled(False)

    def process_image(self,image):
        start=len(self.history)
        super().process_image(image)
        for i,text in enumerate(list(self.history)[start:],start):
            try:
                title=describe(text).splitlines()[0]
            except ValueError:
                title='普通文本  ·  '+' '.join(text.split())[:14]
            self.result_list.item(i).setText(f'{i+1:02}    {title}')

    def open_device(self):
        return Camera()

    def release_camera(self):
        super().release_camera()
        self.manual_exposure.setChecked(False)
        self.exposure_status.setText('自动曝光')
        self.camera_button.setText('打开摄像头')
        self.statusBar().showMessage('摄像头已关闭')

    def start_camera(self):
        super().start_camera()
        self.camera_button.setText('重新打开摄像头' if self.camera else '重试摄像头')


class Import(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.owner=parent
        layout=panel(self,'扫码导入参数','二维码    /    本机识别')
        self.reader=Reader()
        self.reader.setWindowFlags(Qt.WindowType.Widget)
        layout.addWidget(self.reader,1)
        self.info=label('选择识别记录后预览参数。普通二维码仅显示文本，不会打开链接。','info')
        detail=self.reader.result_list.parentWidget().layout()
        detail.insertWidget(2,self.info)
        self.load=button('载入参数',self.apply,'primary')
        self.load.setEnabled(False)
        detail.addWidget(self.load)
        self.reader.result_list.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Expanding)
        self.reader.payload.textChanged.connect(self.inspect)
        top=self.reader.centralWidget().layout()
        # Camera and exposure controls share the first two rows.
        top.removeWidget(self.reader.enhanced)
        top.itemAt(0).layout().addWidget(self.reader.enhanced)
        self.resize(min(960,self.screen().availableGeometry().width()-36),
                    min(665,self.screen().availableGeometry().height()-62))

    def inspect(self):
        text=self.reader.payload.toPlainText()
        self.load.setEnabled(False)
        self.reader.copy_btn.setEnabled(bool(text))
        self.reader.payload.hide()
        self.reader.copy_btn.setText('复制参数文本')
        if not text:
            self.info.setText('等待识别参数码')
            return
        try:
            self.info.setText(describe(text))
            self.load.setEnabled(True)
        except ValueError as exc:
            self.info.setText(str(exc)+' · 不会执行内容')
            self.reader.payload.show()
            self.reader.copy_btn.setText('复制原文')

    def apply(self):
        text=self.reader.payload.toPlainText()
        try:
            idx,_=parse(text)
            ws=self.owner.workspace
            if ws.busy():
                raise ValueError('请等待多孔结构计算完成。')
            self.reader.release_camera()
            if QMessageBox.question(self,'确认载入',f'替换「{TITLES[idx]}」当前参数及局部标记？\n不会自动计算或覆盖工程文件。',
                                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
            self.owner.receiving_recipe=True
            try:
                page=ws.activate(idx)
            finally:
                self.owner.receiving_recipe=False
            if page is None:
                raise ValueError('工作区不可用。')
            apply_recipe(page,text,idx)
            self.accept()
            self.owner.statusBar().showMessage('参数已载入，请核对后点击生成。',8000)
        except ValueError as exc:
            QMessageBox.warning(self,'无法载入',str(exc))

    def done(self,code):
        self.reader.closed=True
        self.reader.release_camera()
        super().done(code)


def show_dialog(w,share):
    if share:
        index=w.workspace.active
        if not index:
            QMessageBox.information(w,'分享参数','请先切换到周期多孔或梯度多孔。')
            return
        text=encode(w.workspace.pages[index],index)
        dialog=Share(w,text)
    else:
        dialog=Import(w)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
