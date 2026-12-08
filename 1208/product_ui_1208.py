"""Course product metadata, camera navigation and responsive presentation."""
from importlib.metadata import version,PackageNotFoundError
from PyQt6.QtCore import QObject,QEvent,QTimer,Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QDialog,QVBoxLayout,QLabel,QDialogButtonBox,QComboBox,QToolBar
import vtk
from final_ui_1208 import line_icon

APP_NAME='层构 LayerLab'
APP_VERSION='0.3.0-course'


class ProductUI(QObject):
    def __init__(self,w):
        super().__init__(w)
        self.w=w;self.axes=None;self.cube=None;self.auto_hidden=False
        self.dock=w.findChild(__import__('PyQt6.QtWidgets',fromlist=['QDockWidget']).QDockWidget,'objectsDock')
        self.icon=line_icon('<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>')
        w.setWindowIcon(self.icon)
        w.setWindowTitle(f'{APP_NAME} · 模型加工与打印辅助')
        helpmenu=w.menuBar().addMenu('帮助')
        guide=helpmenu.addAction('操作引导');guide.triggered.connect(self.guide)
        about=helpmenu.addAction('关于层构');about.triggered.connect(self.about)
        viewmenu=w.menuBar().actions()[1].menu()
        self.objects_action=self.dock.toggleViewAction();self.objects_action.setText('对象面板')
        viewmenu.addAction(self.objects_action)
        self.camera_choice=QComboBox();self.camera_choice.addItems(('视角：等轴测','俯视 · XY','前视 · XZ','右视 · YZ'))
        self.camera_choice.setToolTip('只改变观察相机，不改变模型姿态或导出几何')
        self.camera_choice.activated.connect(self.change_camera)
        toolbar=w.findChild(QToolBar);toolbar.addSeparator();toolbar.addWidget(self.camera_choice)
        self.ready=QLabel('载入主体 A 开始加工，或从“工程 → 实用测试模型”选择样例')
        self.ready.setProperty('textRole','secondary');self.ready.setWordWrap(True)
        w.edit_panel.layout().insertWidget(0,self.ready)
        self.timer=QTimer(self);self.timer.setInterval(350);self.timer.timeout.connect(self.update_context);self.timer.start()
        w.installEventFilter(self)
        QTimer.singleShot(0,self.initialize_navigation)
        self.update_context()

    def update_context(self):
        w=self.w
        self.ready.setVisible(not any(mesh is not None for mesh in w.sources.values()))
        template=getattr(w,'_template_source',None)
        name=(template.stem+' · 模板') if template else w.project_path.name if w.project_path else '未命名工程'
        w.setWindowTitle(f'{APP_NAME} · {name}'+(' *' if w.dirty else ''))

    def initialize_navigation(self):
        w=self.w
        if not w.isVisible():return
        if self.axes is None:
            axes=vtk.vtkAxesActor();axes.SetTotalLength(1,1,1)
            self.axes=vtk.vtkOrientationMarkerWidget()
            self.axes.SetOrientationMarker(axes)
            self.axes.SetInteractor(w.render_window.GetInteractor())
            self.axes.SetViewport(0,0,.16,.20)
            self.axes.SetEnabled(1);self.axes.InteractiveOff()
            if hasattr(vtk,'vtkCameraOrientationWidget'):
                self.cube=vtk.vtkCameraOrientationWidget();self.cube.SetParentRenderer(w.renderer)
                rep=self.cube.GetRepresentation();rep.SetSize(76,76);rep.AnchorToUpperRight();rep.SetPadding(12,12)
        self.axes.SetEnabled(1)
        if self.cube is not None:self.cube.On()

    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.Resize:
            narrow=self.w.size().width()<1180
            if narrow and self.dock.isVisible():
                self.dock.hide();self.auto_hidden=True
            elif not narrow and self.auto_hidden:
                self.dock.show();self.auto_hidden=False
        elif event.type()==QEvent.Type.Close:
            if self.cube is not None:self.cube.Off()
            if self.axes is not None:self.axes.SetEnabled(0)
            QTimer.singleShot(0,self.initialize_navigation)
        return False

    def change_camera(self,index):
        w=self.w
        if w.tabs.currentWidget() is w.edit_panel:w.frame_editor()
        else:w.reset_view()
        camera=w.renderer.GetActiveCamera();center=camera.GetFocalPoint();distance=max(camera.GetDistance(),1)
        direction,up=(((1,-2,1.2),(0,0,1)),((0,0,1),(0,1,0)),((0,-1,0),(0,0,1)),((1,0,0),(0,0,1)))[index]
        import numpy as np
        direction=np.asarray(direction,float);direction/=np.linalg.norm(direction)
        camera.SetPosition(*(np.asarray(center)+distance*direction));camera.SetViewUp(*up)
        w.renderer.ResetCameraClippingRange();w.render_window.Render()

    def dialog(self,title,text):
        dialog=QDialog(self.w);dialog.setWindowTitle(title);dialog.setMinimumWidth(440)
        layout=QVBoxLayout(dialog);label=QLabel(text);label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText);label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(label);buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject);layout.addWidget(buttons);dialog.exec()

    def about(self):
        packages=[]
        for name in ('PyQt6','vtk','trimesh','manifold3d','opencv-python'):
            try:value=version(name)
            except PackageNotFoundError:value='当前环境未找到该分发包'
            packages.append(f'{name}  {value}')
        self.dialog('关于层构',f'{APP_NAME}\n版本 {APP_VERSION}\n\nPython 与 3D 打印课程期末项目\n开发者：刘雨轩（mynameisliuyuxuan-cell）\n\n'+
            '\n'.join(packages)+'\n\n切片：本机 PrusaSlicer\n工程保存源模型与参数；STL 仅导出几何。\n\n视觉审查参考 Unslop · Damir Sokolovsky · CC BY 4.0')

    def guide(self):
        self.dialog('操作引导','1 载入主体 A，载入或创建工具 B。\n2 在变换页设置位置、旋转、倍率或尺寸。\n3 预览布尔/阵列；确认后应用或导出。\n4 送入切片，计算后查看实际路径。\n\nCtrl+S 保存工程；Ctrl+Z 撤销；Ctrl+Shift+Z 重做；F 聚焦。\n小窗口可从“视图 → 对象面板”重新打开列表。\n右上导航与视角下拉只改变相机，不旋转实际模型。')


def install(w):
    w.product_ui=ProductUI(w)
