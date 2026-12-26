"""Application-level privacy lock and local, opt-in camera access."""
import ctypes
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
from pathlib import Path

import numpy as np
from PyQt6.QtCore import Qt, QTimer, QObject, QEvent, QSaveFile, QIODevice
from PyQt6.QtGui import QShortcut, QKeySequence
from PyQt6.QtWidgets import (QApplication, QDialog, QLabel, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QMessageBox, QComboBox, QToolButton, QWidget, QSizePolicy)

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'1124'))
STYLE=(HERE/'access.qss').read_text(encoding='utf8')
PROFILE=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'LayerLab'/'Privacy'/'owner.dat'


def label(text, role='muted'):
    l=QLabel(text)
    l.setTextFormat(Qt.TextFormat.PlainText)
    l.setObjectName(role)
    l.setWordWrap(True)
    return l


def button(text, slot, role=''):
    b=QPushButton(text)
    b.setObjectName(role)
    b.setAutoDefault(False)
    b.clicked.connect(slot)
    return b


def panel(dialog,title,section):
    dialog.setWindowTitle('LayerLab   /   '+title)
    dialog.setStyleSheet(STYLE)
    box=QVBoxLayout(dialog)
    box.setContentsMargins(24,20,24,22)
    box.setSpacing(12)
    box.addWidget(label('LayerLab     /     '+section,'kicker'))
    box.addWidget(label(title,'title'))
    return box


class Camera:
    active=None

    def __init__(self):
        import cv2
        if Camera.active:
            Camera.active.release()
        self.device=cv2.VideoCapture(0,cv2.CAP_DSHOW)
        Camera.active=self
        if self.isOpened():
            self.set(cv2.CAP_PROP_AUTO_EXPOSURE,1)

    def __getattr__(self,key):
        return getattr(self.device,key)

    def release(self):
        import cv2
        try:
            if self.device.isOpened():
                self.device.set(cv2.CAP_PROP_AUTO_EXPOSURE,1)
        finally:
            self.device.release()
            if Camera.active is self:
                Camera.active=None


def protect(data, decrypt=False):
    """Windows DPAPI, user scope; no key or profile shipped in the bundle."""
    class Blob(ctypes.Structure):
        _fields_=[('size',ctypes.c_uint32),('ptr',ctypes.c_void_p)]
    buf=ctypes.create_string_buffer(data)
    src=Blob(len(data),ctypes.addressof(buf))
    dest=Blob()
    api=ctypes.windll.crypt32
    fn=api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dest)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(dest.ptr,dest.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dest.ptr))


def read_profile():
    if not PROFILE.exists():
        return None
    data=json.loads(protect(PROFILE.read_bytes(),True))
    face=np.asarray(data['face'],dtype=np.float32)
    if face.shape!=(128,) or not np.isclose(np.linalg.norm(face),1,atol=.01):
        raise ValueError('档案无效')
    return data


def save(data):
    PROFILE.parent.mkdir(parents=True,exist_ok=True)
    buf=protect(json.dumps(data,allow_nan=False).encode())
    f=QSaveFile(str(PROFILE))
    if not f.open(QIODevice.OpenModeFlag.WriteOnly) or f.write(buf)!=len(buf) or not f.commit():
        raise OSError(f.errorString())


def derive(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()


class Password(QDialog):
    def __init__(self,data=None,parent=None):
        super().__init__(parent)
        self.setMinimumWidth(400)
        self.data=data
        layout=panel(self,'验证备用密码' if data else '设置备用密码','安全与隐私')
        self.inputs=[]
        for hint in (['输入备用密码'] if data else ['至少 8 个字符','再次输入密码']):
            edit=QLineEdit()
            edit.setEchoMode(QLineEdit.EchoMode.Password)
            edit.setPlaceholderText(hint)
            edit.setMaxLength(128)
            self.inputs.append(edit)
            layout.addWidget(edit)
        self.inputs[-1].returnPressed.connect(self.check)
        self.note=label('摄像头不可用时，可使用备用密码。')
        layout.addWidget(self.note)
        self.submit=button('确认' if data else '下一步 · 录入人脸',self.check,'primary')
        layout.addWidget(self.submit)

    def check(self):
        if not self.submit.isEnabled():
            return
        text=self.inputs[0].text()
        if self.data:
            if not hmac.compare_digest(derive(text,self.data['salt']),self.data['digest']):
                self.note.setText('密码不正确，请稍后重试。')
                self.submit.setEnabled(False)
                QTimer.singleShot(1800,lambda:self.submit.setEnabled(True))
                return
        else:
            if len(text.strip())<8 or text!=self.inputs[1].text():
                self.note.setText('两次密码须一致，且不少于 8 个字符。')
                return
            salt=secrets.token_hex(16)
            self.data=dict(salt=salt,digest=derive(text,salt),idle=0)
        for field in self.inputs:
            field.clear()
        self.accept()


def face_dialog(data=None):
    from face_login import FaceLogin
    class Face(FaceLogin):
        def open_device(self):
            return Camera()

        def update_light(self):
            super().update_light()
            self.setStyleSheet(STYLE+'QDialog {background:'+self.light_color()+';}')

        def backup(self):
            self.release_camera()
            self.preview.clear()
            if Password(data,self).exec():
                self.accept()
            else:
                self.start_camera()

        def scan(self):
            collecting=self.collecting
            super().scan()
            if collecting and not self.collecting and self.owner is not None:
                self.enroll.hide()
                self.action.show()
                self.note.setText('完成动作验证后才保存档案。关闭窗口将放弃录入。')

        def start_camera(self):
            super().start_camera()
            self.action.setVisible(self.owner is not None or self.camera is None)
            if self.camera is None:
                self.preview.setText('未连接摄像头')
                self.motion_detail.setText('请检查摄像头权限和其他程序占用情况。')
                self.status.setText('摄像头不可用，请连接设备后重试')
                self.motion_progress.hide()
                self.action.setObjectName('primary')
            else:
                self.motion_progress.show()
                self.preview.setText('等待画面…')
                if self.owner is None:
                    self.status.setText('正对镜头，准备好后点击「开始录入」')
                    self.motion_detail.setText('保持光线均匀，录入时缓慢转动头部。')

    face=Face(integrated=True,owner=None if data is None else np.asarray(data['face'],np.float32))
    face.setWindowTitle('层构 LayerLab   /   '+('解锁工作台' if data else '录入人脸'))
    face.status.setStyleSheet('')
    face.status.setObjectName('guide')
    face.status.setMinimumHeight(60)
    face.preview.setObjectName('view')
    face.preview.setText('正在准备摄像头…')
    face.motion_progress.setTextVisible(False)
    face.controls.setSpacing(8)
    face.controls.insertWidget(0,label('LayerLab     /     本机安全锁','kicker'))
    face.controls.insertWidget(1,label('验证身份' if data else '录入人脸','title'))
    face.note.setObjectName('muted')
    face.note.setText('通过相似度比对后，按画面提示完成动作。' if data else
                      '仅在本机保存人脸特征，不保存照片。采集 12 帧后，请再完成一次验证。')
    face.light_report.hide()
    face.light_button.hide()
    face.enroll.setVisible(not data)
    face.action.setVisible(bool(data))
    face.action.setObjectName('primary')
    face.enroll.setObjectName('primary')
    face.enroll.setText('开始录入')
    if data:
        face.controls.addWidget(button('使用备用密码',face.backup))
    face.large_light.setChecked(False)
    for b in face.findChildren(QPushButton):
        b.setAutoDefault(False)
    face.update_light()
    return face


def unlock():
    try:
        data=read_profile()
    except Exception:
        QMessageBox.critical(None,'安全锁','无法解密本机档案，请使用录入时的 Windows 账户。')
        return False
    if not data:
        return True
    try:
        dialog=face_dialog(data)
    except Exception:
        QMessageBox.warning(None,'人脸组件不可用','请使用备用密码解锁。')
        return bool(Password(data).exec())
    return bool(dialog.exec())


class Settings(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumWidth(455)
        layout=panel(self,'人脸安全锁','设置    /    安全与隐私')
        self.data=read_profile()
        layout.addWidget(label('已开启   ·   启动时验证身份' if self.data else '未开启   ·   启动时直接进入工作台','info'))
        layout.addWidget(label('本机验证采用人脸比对和动作检测。人脸特征保存在当前 Windows 账户下，不写入工程或二维码。'))
        layout.addWidget(label('仅用于应用隐私保护，不加密工程文件。请记好备用密码。'))
        row=QHBoxLayout()
        row.addWidget(label('无操作自动锁定'))
        self.idle=QComboBox()
        for n in (0,5,15,30):
            self.idle.addItem(f'{n} 分钟' if n else '关闭',n)
        self.idle.setCurrentIndex(self.idle.findData(self.data['idle'] if self.data else 0))
        row.addWidget(self.idle)
        layout.addLayout(row)
        layout.addWidget(label('快捷键    Ctrl + L     立即锁定工作台'))
        if self.data:
            layout.addWidget(button('保存自动锁定设置',self.update_idle,'primary'))
            layout.addWidget(button('重新录入并更新密码',self.setup))
            layout.addWidget(button('关闭并删除本机档案',self.remove,'danger'))
        else:
            layout.addWidget(button('设置密码并录入人脸',self.setup,'primary'))
        layout.addWidget(button('返回工作台',self.reject))

    def commit(self,data):
        try:
            save(dict(data,idle=self.idle.currentData()))
        except Exception as exc:
            QMessageBox.warning(self,'保存失败',str(exc))
            return
        self.accept()

    def update_idle(self):
        if Password(self.data,self).exec():
            self.commit(self.data)

    def setup(self):
        if self.data and not Password(self.data,self).exec():
            return
        pw=Password(parent=self)
        if not pw.exec():
            return
        try:
            face=face_dialog()
            if face.exec() and face.owner is not None:
                self.commit(dict(pw.data,face=face.owner.tolist()))
        except Exception as exc:
            QMessageBox.warning(self,'录入失败',str(exc))

    def remove(self):
        if Password(self.data,self).exec():
            try:
                PROFILE.unlink()
                self.accept()
            except OSError as error:
                QMessageBox.warning(self,'删除失败',str(error))


class Lock(QObject):
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.locked=False
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(2000)
        QApplication.instance().installEventFilter(self)
        self.refresh()

    def refresh(self):
        self.last=time.monotonic()
        data=read_profile()
        self.idle=data['idle'] if data else 0

    def eventFilter(self,obj,event):
        if event.type() in (QEvent.Type.KeyPress,QEvent.Type.MouseMove,QEvent.Type.MouseButtonPress,QEvent.Type.Wheel):
            self.last=time.monotonic()
        return False

    def tick(self):
        if self.idle and time.monotonic()-self.last>60*self.idle and QApplication.activeModalWidget() is None:
            self.lock()

    def settings(self):
        try:
            if Settings(self.w).exec():
                self.refresh()
                self.w.statusBar().showMessage('安全设置已更新',4000)
        except Exception as e:
            QMessageBox.warning(self.w,'安全设置不可用',str(e))

    def lock(self):
        if self.locked or not self.w.isVisible():
            return
        if not PROFILE.exists():
            self.settings()
            return
        self.locked=True
        app=QApplication.instance()
        old=app.quitOnLastWindowClosed()
        app.setQuitOnLastWindowClosed(False)
        self.w.hide()
        while not unlock():
            if QMessageBox.question(None,'工作台已锁定','退出软件？未保存的修改会丢失。选择“否”重新验证。',
                                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
                app.quit()
                return
        self.w.show()
        self.w.raise_()
        self.w.activateWindow()
        app.setQuitOnLastWindowClosed(old)
        self.last=time.monotonic()
        self.locked=False


def install(w):
    w.privacy=Lock(w)
    menu=w.menuBar().addMenu('设置')
    menu.addAction('安全与隐私…',w.privacy.settings)
    menu.addAction('立即锁定    Ctrl+L',w.privacy.lock)
    w.lock_key=QShortcut(QKeySequence('Ctrl+L'),w.workspace.nav)
    w.lock_key.activated.connect(w.privacy.lock)
    def open_qr(share):
        try:
            from sharing_1208 import show_dialog
            show_dialog(w,share)
        except Exception as e:
            QMessageBox.warning(w,'二维码功能不可用',str(e))
    menu=w.menuBar().addMenu('二维码')
    menu.addAction('扫码导入参数…',lambda:open_qr(False))
    menu.addAction('分享当前参数…',lambda:open_qr(True))
    bar=w.workspace.chrome_toolbar
    gap=QWidget()
    gap.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
    bar.addWidget(gap)
    quick=QToolButton()
    quick.setText('扫码导入')
    quick.setToolTip('打开摄像头或从图片读取结构参数')
    quick.clicked.connect(lambda:open_qr(False))
    bar.addWidget(quick)
    share=QToolButton()
    share.setText('分享参数')
    share.setToolTip('在周期或梯度多孔页生成离线参数二维码')
    share.clicked.connect(lambda:open_qr(True))
    share.setEnabled(False)
    w.workspace.stack.currentChanged.connect(lambda i:share.setEnabled(i>0))
    bar.addWidget(share)
