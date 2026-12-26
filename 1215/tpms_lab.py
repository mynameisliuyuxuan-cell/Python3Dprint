"""在 PyCharm 直接运行本文件。"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PyQt6.QtWidgets import (QApplication,QMainWindow,QWidget,QHBoxLayout,QVBoxLayout,
    QLabel,QPushButton,QComboBox,QFormLayout,QDoubleSpinBox,QSlider,QFileDialog,
    QMessageBox,QScrollArea,QCheckBox,QTabWidget)
from PyQt6.QtCore import Qt,QTimer,QEvent
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
import vtk
import trimesh as tm
import numpy as np
from fields import CAT,KINDS,NAMES,build,load_model
import psutil, math
from inspection import section,measure,overlay,display_surface
from threading import Event

def parallel_fit_scale(bounds,camera,aspect,*,fill=.82,rotate=False):
    """Fit projected bounding box in both axes, without altering aspect or view pose."""
    bounds = np.asarray(bounds,dtype=float)
    center = bounds.mean(axis=0)
    half = (bounds[1]-bounds[0])*.5
    focal = np.asarray(camera.GetFocalPoint())
    forward = np.asarray(camera.GetDirectionOfProjection())
    up = np.asarray(camera.GetViewUp())
    right = np.cross(forward,up)
    right /= max(np.linalg.norm(right),1e-12)
    up = np.cross(right,forward)
    up /= max(np.linalg.norm(up),1e-12)
    # During automatic azimuth rotation preserve the maximum radial projection.
    if rotate and np.allclose(center,focal) and abs(right[2])<.005:
        radial = np.linalg.norm(half[:2])
        h = radial*np.linalg.norm(up[:2])+half[2]*abs(up[2])
        w = radial
    else:
        h = np.dot(abs(up),half)+abs(np.dot(up,center-focal))
        w = np.dot(abs(right),half)+abs(np.dot(right,center-focal))
    return max(h,w/max(aspect,.1),.001)/fill


def export_checked(m,path):
    if not m.is_volume:
        raise ValueError('网格未通过封闭实体检查')
    if len(m.faces)>1000000:
        from large_export import write
        write(m,Path(path))
        return m
    m = tm.Trimesh(m.vertices,m.faces,process=False)
    from io import BytesIO
    raw = m.export(file_type='stl')
    check = tm.load_mesh(BytesIO(raw),file_type='stl')
    if not check.is_volume or not np.isclose(m.volume,check.volume,rtol=1e-4):
        raise ValueError('STL 回读未通过，建议调整精度或阈值')
    with Path(path).open('xb') as f:
        f.write(raw)
    return check

def prepare(*args,art=False,diameter=1,target=1500,iterations=0,cancel=None):
    result = build(*args)
    for m in result[0]:
        if art:
            from filigree import sculpture
            m.visual,m.rods,m.before,m.after,m.components = sculpture(m.data,diameter,target,iterations,cancel)
            m.rounds = iterations
        else:
            m.visual = display_surface(m)
    return result


class Lab(QMainWindow):
    def __init__(self, parent=None, *, initial=True):
        super().__init__(parent)
        self.embedded = parent is not None
        if self.embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
        self.setWindowTitle('1215    /    TPMS   三周期极小曲面实验室')
        self.resize(1320,840)
        self.pool = ThreadPoolExecutor(1)
        self.job = self.path = None
        self.rows = []
        center = QWidget()
        self.setCentralWidget(center)
        layout = QHBoxLayout(center)
        if self.embedded:
            layout.setContentsMargins(8,6,8,8)
            layout.setSpacing(10)
        self.view = QVTKRenderWindowInteractor(center)
        layout.addWidget(self.view,1)
        self.win = self.view.GetRenderWindow()
        self.win.SetMultiSamples(0)
        self.view.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        observer = None
        if self.embedded:
            right = QWidget()
            right.setFixedWidth(326)
            layout.addWidget(right)
            side = QVBoxLayout(right)
            side.setContentsMargins(0,0,0,0)
            side.setSpacing(8)
            tabs = QTabWidget()
            tabs.setObjectName('inspectorTabs')
            side.addWidget(tabs,1)
            tabs.addTab(scroll,'结构参数')
            view_scroll = QScrollArea()
            view_scroll.setWidgetResizable(True)
            view_panel = QWidget()
            view_scroll.setWidget(view_panel)
            tabs.addTab(view_scroll,'观察与输出')
            observer = QVBoxLayout(view_panel)
            observer.setContentsMargins(10,8,10,10)
            observer.setSpacing(8)
        else:
            scroll.setFixedWidth(316)
            layout.addWidget(scroll)
        panel = QWidget()
        scroll.setWidget(panel)
        box = QVBoxLayout(panel)
        if self.embedded:
            box.setContentsMargins(10,8,10,10)
            box.setSpacing(8)
        else:
            side = box
        title = QLabel('结构预设' if self.embedded else 'TPMS    /    结构实验')
        if self.embedded:
            title.setObjectName('inspectorHeading')
        else:
            title.setStyleSheet('font-size:20px;font-weight:600;color:#8ed6c1')
        box.addWidget(title)
        self.demo = QPushButton('演示 · 柱状与薄壁对比')
        self.demo.clicked.connect(self.example)
        if not self.embedded:
            box.addWidget(self.demo)
        self.spin_demo = QPushButton('旋节型 · 随机多孔对比')
        self.spin_demo.clicked.connect(self.spinodal)
        if not self.embedded:
            box.addWidget(self.spin_demo)
        self.art_demo = QPushButton('蜂窝雕塑 · P 型单胞')
        self.art_demo.clicked.connect(self.gallery)
        if self.embedded:
            self.preset_bar = QWidget(panel)
            preset_layout = QHBoxLayout(self.preset_bar)
            preset_layout.setContentsMargins(0,0,0,0)
            preset_layout.setSpacing(6)
            selection = QComboBox()
            selection.addItems(['柱状 / 薄壁对比','随机旋节型','蜂窝 P 型单胞'])
            selection.setToolTip('选择示例并应用，将替换当前参数。')
            preset_layout.addWidget(selection,1)
            apply = QPushButton('应用')
            apply.clicked.connect(lambda _: (self.demo,self.spin_demo,self.art_demo)[selection.currentIndex()].click())
            preset_layout.addWidget(apply)
            box.addWidget(self.preset_bar)
        else:
            box.addWidget(self.art_demo)
        self.params = QWidget()
        box.addWidget(self.params)
        form = QFormLayout(self.params)
        form.setContentsMargins(0,6,0,6)
        if self.embedded:
            form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            form.setVerticalSpacing(5)
            form.setHorizontalSpacing(10)
        def heading(label):
            if self.embedded:
                h = QLabel(label)
                h.setObjectName('inspectorHeading')
                form.addRow(h)
                return h
        def combo(label,items):
            widget = QComboBox()
            widget.addItems(items)
            form.addRow(label,widget)
            widget.currentIndexChanged.connect(self.dirty)
            return widget
        def number(label,value,lo,hi,step,unit=''):
            w = QDoubleSpinBox()
            w.setDecimals(0 if step==1 else 2)
            w.setRange(lo,hi)
            w.setSingleStep(step)
            w.setValue(value)
            w.setSuffix(unit)
            form.addRow(label,w)
            w.valueChanged.connect(self.dirty)
            return w
        heading('01   结构与范围')
        self.mode = combo('显示',['六种结构对比','单个结构','左右 · 柱状与薄壁','零厚度曲面 F = 0','镂空雕塑 · 预览'])
        self.shape = combo('裁剪范围',['立方体','折纸猫 · 1027','导入 STL / OBJ'])
        self.open = QPushButton('选择模型文件…')
        form.addRow(self.open)
        self.open.clicked.connect(self.choose)
        self.scale = QCheckBox('导入后等比调整长边')
        form.addRow(self.scale)
        self.scale.toggled.connect(self.dirty)
        self.size = number('长边',48,.1,5000,.1,' mm')
        self.kind = combo('曲面',KINDS)
        self.form = form
        self.wall = combo('实体化',['柱状 · 单侧','壁状 · 双侧'])
        self.count = number('长边周期数',3,1,30,1)
        self.unit = number('单元尺寸',16,.01,5000,.1,' mm')
        self.unit.editingFinished.connect(self.from_unit)
        self.unit.setToolTip('输入后按回车，按最近整数周期数重算')
        heading('02   壁厚与阈值')
        self.low = number('底部阈值',.32,-1,1,.02)
        self.gradient = QCheckBox('沿 Z 渐变阈值')
        self.gradient.toggled.connect(self.dirty)
        form.addRow(self.gradient)
        self.high = number('顶部阈值',.55,-1,1,.02)
        self.shell = number('保留外壳',0,0,12,.2,' mm')
        self.mm = QCheckBox('壁状使用近似物理壁厚')
        form.addRow(self.mm)
        self.mm.toggled.connect(self.dirty)
        self.bottom = number('底部壁厚',.4,.01,20,.05,' mm')
        self.top = number('顶部壁厚',.6,.01,20,.05,' mm')
        heading('03   网格精度')
        self.quality = combo('采样',['自动 · 预览','自动 · 精细','手动'])
        self.res = number('长边采样格数',80,40,600,8)
        self.res.setDecimals(0)
        heading('04   补充工具')
        self.diameter = number('圆杆直径',1,.05,10,.05,' mm')
        self.density = number('网格目标面数',1500,300,8000,100)
        self.density.setDecimals(0)
        self.weave = combo('网孔排列',['均匀蜂窝','原始对偶网'])
        self.rounds = number('松弛次数',30,5,80,1)
        self.rounds.setToolTip('近似曲面质心松弛与局部换边，次数增加不保证六边形更多')
        self.seed = number('随机种子',1215,0,999999,1)
        self.reseed = QPushButton('换种子并生成')
        self.reseed.clicked.connect(self.shuffle)
        form.addRow(self.reseed)
        self.cell = QPushButton('取当前周期尺寸 · 生成单胞')
        self.cell.clicked.connect(self.single_cell)
        form.addRow(self.cell)
        self.plan = QLabel()
        self.plan.setWordWrap(True)
        self.plan.setObjectName('inspectorEstimate')
        side.addWidget(self.plan)
        self.cancel = QPushButton('取消计算')
        self.cancel.clicked.connect(lambda: self.stop.set())
        self.cancel.hide()
        side.addWidget(self.cancel)
        self.run = QPushButton('生成结构')
        self.run.setObjectName('primary')
        self.run.clicked.connect(self.generate)
        side.addWidget(self.run)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName('inspectorStatus')
        side.addWidget(self.status)
        if self.embedded:
            box.addStretch()
            box = observer
            heading_view = QLabel('剖切与测量')
            heading_view.setObjectName('inspectorHeading')
            box.addWidget(heading_view)
            self.status.setMinimumHeight(48)
            self.run.setMinimumHeight(34)
            self.run.setToolTip('生成或更新当前结构，计算完成后可导出或送回工作台。')
        self.spin = QCheckBox('同步自动旋转')
        self.spin.setChecked(True)
        box.addWidget(self.spin)
        self.axis = QComboBox()
        self.axis.addItems(['Z · 水平剖切','X · 侧向剖切','Y · 纵向剖切'])
        self.axis.currentIndexChanged.connect(self.clip)
        box.addWidget(self.axis)
        self.probe = QCheckBox('测厚 · 左键点蓝色壁面')
        self.probe.toggled.connect(self.probing)
        box.addWidget(self.probe)
        self.readout = QLabel('橙色为材料截面，空白为孔隙')
        self.readout.setWordWrap(True)
        box.addWidget(self.readout)
        self.cutLabel = QLabel()
        box.addWidget(self.cutLabel)
        self.cut = QSlider(Qt.Orientation.Horizontal)
        self.cut.setRange(1,100)
        self.cut.setValue(100)
        self.cut.valueChanged.connect(self.clip)
        box.addWidget(self.cut)
        reset = QPushButton('重置视角')
        reset.clicked.connect(self.reset)
        box.addWidget(reset)
        if self.embedded:
            output_heading = QLabel('结果与导出')
            output_heading.setObjectName('inspectorHeading')
            box.addWidget(output_heading)
        self.pick = QComboBox()
        self.pick.currentIndexChanged.connect(self.stats)
        box.addWidget(self.pick)
        self.info = QLabel()
        self.info.setWordWrap(True)
        box.addWidget(self.info)
        self.save = QPushButton('导出所选完整 STL')
        self.save.clicked.connect(self.export)
        box.addWidget(self.save)
        box.addStretch()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.view.Initialize()
        self.view.GetRenderWindow().GetInteractor().AddObserver('LeftButtonPressEvent',self.clicked,1.0)
        self.lengths = {CAT:float(max(load_model(CAT).extents))}
        self.dirty()
        if not initial:
            self.dirty()
        elif "--art" in sys.argv:
            self.gallery()
        elif "--spinodoid" in sys.argv:
            self.spinodal()
        elif "--demo" in sys.argv:
            self.example()
        else:
            self.generate()
        self.timer.start(40)
        if self.embedded:
            self.view.installEventFilter(self)

    def eventFilter(self,obj,event):
        if self.embedded and obj is self.view and event.type()==QEvent.Type.Resize and self.rows:
            before, after = event.oldSize(), event.size()
            if before.width()>0 and before.height()>0 and after.width()>0 and after.height()>0:
                # Keep user orientation/zoom while restoring margin lost to aspect changes.
                fraction = .5 if len(self.rows)==2 else 2/3 if len(self.rows)>1 else 1
                old = before.width()/before.height()*fraction
                new = after.width()/after.height()*fraction
                bounds = np.array((self.lo,self.hi))
                settings = dict(fill=.83,rotate=self.spin.isChecked())
                ratio = parallel_fit_scale(bounds,self.camera,new,**settings)/parallel_fit_scale(bounds,self.camera,old,**settings)
                self.camera.SetParallelScale(self.camera.GetParallelScale()*ratio)
        return super().eventFilter(obj,event)

    def choose(self):
        file,_ = QFileDialog.getOpenFileName(self,'打开实体','','模型 (*.stl *.obj)')
        if file:
            try:
                self.lengths[Path(file)] = float(max(load_model(file).extents))
            except Exception as e:
                QMessageBox.warning(self,'模型检查',str(e))
                return
            self.path = Path(file)
            self.open.setText(self.path.name[:26])
            self.open.setToolTip(file)
            self.dirty()

    def gallery(self):
        self.count.setValue(1)
        self.shape.setCurrentIndex(0)
        self.mode.setCurrentIndex(4)
        self.kind.setCurrentIndex(0)
        self.size.setValue(100)
        self.diameter.setValue(1)
        self.density.setValue(1500)
        self.weave.setCurrentIndex(0)
        self.rounds.setValue(30)
        self.quality.setCurrentIndex(0)
        self.cut.setValue(100)
        self.spin.setChecked(False)
        self.generate()

    def shuffle(self):
        self.seed.setValue((int(self.seed.value())+1)%1000000)
        self.generate()

    def spinodal(self):
        self.count.setValue(4)
        self.shape.setCurrentIndex(0)
        self.mode.setCurrentIndex(2)
        self.kind.setCurrentIndex(4)
        self.quality.setCurrentIndex(0)
        self.size.setValue(48)
        self.mm.setChecked(True)
        self.gradient.setChecked(False)
        self.bottom.setValue(1.6)
        self.low.setValue(0)
        self.shell.setValue(0)
        self.spin.setChecked(False)
        self.cut.setValue(100)
        self.generate()

    def example(self):
        self.count.setValue(1)
        self.shape.setCurrentIndex(0)
        self.mode.setCurrentIndex(2)
        self.kind.setCurrentIndex(1)
        self.quality.setCurrentIndex(0)
        self.size.setValue(16)
        self.mm.setChecked(True)
        self.gradient.setChecked(False)
        self.bottom.setValue(1)
        self.low.setValue(0)
        self.shell.setValue(0)
        self.spin.setChecked(False)
        self.axis.setCurrentIndex(0)
        self.cut.setValue(50)
        self.generate()

    def single_cell(self):
        pitch = self.length/self.count.value()
        self.shape.setCurrentIndex(0)
        self.count.setValue(1)
        self.size.setDecimals(4)
        self.size.setMinimum(.001)
        self.size.setValue(pitch)
        self.spin.setChecked(False)
        self.generate()

    def probing(self,on):
        if on:
            self.spin.setChecked(False)
            self.readout.setText('点蓝色曲面，避开外边界、外壳及橙色截面')
        else:
            self.readout.setText('橙色为材料截面，空白为孔隙')
            for _,_,mapper in self.rows:
                mapper.marker.VisibilityOff()
            self.win.Render()

    def clicked(self,iren,event):
        self.spin.setChecked(False)
        if not self.probe.isChecked() or not self.valid:
            return
        x,y = iren.GetEventPosition()
        ren = iren.FindPokedRenderer(x,y)
        for index,(r,m,mapper) in enumerate(self.rows):
            mapper.marker.VisibilityOff()
            if r!=ren:
                continue
            picker = vtk.vtkCellPicker()
            picker.SetTolerance(.0001)
            if not m.sheet or not picker.Pick(x,y,0,r) or picker.GetCellId()<0:
                self.readout.setText('请点蓝色壁面')
                continue
            point = picker.GetPickPosition()
            try:
                d,hit = measure(m,picker.GetCellId(),point)
            except ValueError as exc:
                self.readout.setText(str(exc))
                continue
            self.pick.setCurrentIndex(index)
            self.readout.setText(f'法向穿透距离 {d:.3f} mm · 局部估测')
            sphere = vtk.vtkSphereSource()
            sphere.SetCenter(*point)
            sphere.SetRadius(max(m.samples[2]*.3, .003*max(self.hi-self.lo)))
            mapper.marker.GetMapper().SetInputConnection(sphere.GetOutputPort())
            mapper.marker.VisibilityOn()
        self.win.Render()

    def from_unit(self):
        self.count.setValue(round(self.length/self.unit.value()))
        self.unit.blockSignals(True)
        self.unit.setValue(self.length/self.count.value())
        self.unit.blockSignals(False)
        self.dirty()

    def dirty(self,*_):
        if not hasattr(self,'plan'):
            return
        if self.count.value()>8:
            self.mode.setCurrentIndex(1)
        self.mode.setEnabled(self.count.value()<=8)
        self.mode.setToolTip('超过 8 周期自动使用单结构，限制显存占用')
        single = bool(self.mode.currentIndex())
        self.kind.setEnabled(single)
        random = single and self.kind.currentIndex()==4
        self.form.setRowVisible(self.diameter,self.mode.currentIndex()==4)
        self.form.setRowVisible(self.density,self.mode.currentIndex()==4)
        self.form.setRowVisible(self.weave,self.mode.currentIndex()==4)
        self.form.setRowVisible(self.rounds,self.mode.currentIndex()==4 and self.weave.currentIndex()==0)
        self.form.setRowVisible(self.seed,random)
        self.reseed.setVisible(random)
        self.cell.setVisible(not random)
        self.form.labelForField(self.count).setText('长边波长数' if random else '长边周期数')
        self.form.labelForField(self.unit).setText('特征波长' if random else '单元尺寸')
        self.unit.setToolTip('输入后按回车，按最近整数波长数重算' if random else '输入后按回车，按最近整数周期数重算')
        pair = self.mode.currentIndex()==2
        zero = self.mode.currentIndex()>=3
        self.wall.setEnabled(single and not pair and not zero)
        self.shell.setEnabled(not zero)
        self.gradient.setEnabled(not zero)
        imported = bool(self.shape.currentIndex())
        self.scale.setEnabled(imported)
        self.size.setEnabled(not imported or self.scale.isChecked())
        path = CAT if self.shape.currentIndex()==1 else self.path
        self.length = self.size.value() if self.size.isEnabled() else self.lengths.get(path,self.size.value())
        if not self.size.isEnabled():
            self.size.blockSignals(True)
            self.size.setValue(self.length)
            self.size.blockSignals(False)
        count = int(self.count.value())
        pitch = self.length/count
        if self.sender()!=self.unit:
            self.unit.blockSignals(True)
            self.unit.setValue(pitch)
            self.unit.blockSignals(False)
        self.mm.setEnabled(not zero and (pair or not single or bool(self.wall.currentIndex())))
        mm = self.mm.isEnabled() and self.mm.isChecked()
        self.bottom.setEnabled(mm)
        self.top.setEnabled(mm and self.gradient.isChecked())
        self.low.setEnabled(not zero and (pair or not mm or not single))
        quality = self.quality.currentIndex()
        self.res.setEnabled(quality==2)
        thin = min(self.bottom.value(),self.top.value() if self.gradient.isChecked() else self.bottom.value())
        if quality!=2:
            n = max(80,count*(12 if quality==0 else 20))
            if mm:
                n = max(n,math.ceil(2*self.length/thin))
            self.res.blockSignals(True)
            self.res.setValue(min(n,600))
            self.res.blockSignals(False)
        n = int(self.res.value())
        self.estimate = (n**3*16 + n*n*count*2400*(2 if pair else 1 if single else 6))/2**30
        self.warning = n/count<12 or (mm and thin<1.99*self.length/n)
        term = '波长' if random else '周期'
        self.plan.setText(f'{pitch:.3f} mm / {term} · {n/count:.1f} 格 / {term}\n内存粗估 {self.estimate:.2f} GiB'+(' · 欠采样风险' if self.warning else ''))
        self.open.setVisible(self.shape.currentIndex()==2)
        self.high.setEnabled(self.gradient.isChecked() and self.low.isEnabled())
        if self.embedded:
            hints = (
                (self.kind, '六结构对比自动计算 P/G/D，无需选曲面' if not single else '曲面类型'),
                (self.wall, '单结构实体化时可选柱状或壁状' if not self.wall.isEnabled() else '实体化方式'),
                (self.scale, '裁剪范围选择导入模型时可调整比例'),
                (self.size, '导入原始尺寸；勾选等比调整即可修改' if not self.size.isEnabled() else '结构外形长边长度'),
                (self.low, '零厚度曲面或物理壁厚控制时无需阈值' if not self.low.isEnabled() else '底部等值面阈值'),
                (self.high, '启用沿 Z 渐变阈值、且阈值有效时可调'),
                (self.mm, '仅实体壁状结构支持物理壁厚'),
                (self.bottom, '开启物理壁厚后可调'),
                (self.top, '开启物理壁厚、沿 Z 渐变后可调'),
                (self.res, '自动采样时按周期与最薄壁厚设置；切换手动才可编辑'))
            for widget,hint in hints:
                widget.setToolTip(hint)
                label = self.form.labelForField(widget)
                if label is not None:
                    label.setToolTip(hint)
        self.valid = False
        self.save.setEnabled(False)
        self.status.setText('参数已更改，请重新生成。当前视图保留上次结果。')

    def generate(self):
        if self.job:
            return
        path = [None,CAT,self.path][self.shape.currentIndex()]
        compare = not self.mode.currentIndex()
        pair = self.mode.currentIndex()==2
        zero = self.mode.currentIndex()>=3
        wall = bool(self.wall.currentIndex())
        low = self.low.value()
        high = self.high.value() if self.gradient.isChecked() else low
        if self.shape.currentIndex()==2 and not path:
            self.status.setText('请先选择 STL 或 OBJ 文件')
            return
        mm = self.mm.isEnabled() and self.mm.isChecked()
        if self.estimate>min(10,psutil.virtual_memory().available/2**30*.65):
            self.status.setText('预计占用过高，请切换单结构、预览精度或降低周期数')
            return
        if self.warning:
            self.status.setText('采样不足，请提高采样格数或壁厚，或减少周期数')
            return
        if (compare or ((pair or wall) and not mm and not zero)) and min(low,high)<=0:
            self.status.setText('壁状结构的阈值必须大于零')
            return
        self.pending = NAMES if compare else [self.kind.currentText()+' · '+self.wall.currentText()]
        if pair:
            self.pending = [self.kind.currentText()+' · '+label for label in ('柱状','壁状')]
        if zero:
            self.pending = [self.kind.currentText()+' · 零厚度']
        art = self.mode.currentIndex()==4
        if art:
            if self.count.value()>4 or self.res.value()>160:
                self.status.setText('镂空预览请使用 1–4 个波长，采样不超过 160 格')
                return
            self.pending = [self.kind.currentText()+' · 镂空']
        self.art_demo.setEnabled(False)
        self.spin_demo.setEnabled(False)
        self.demo.setEnabled(False)
        self.params.setEnabled(False)
        if self.embedded:
            self.preset_bar.setEnabled(False)
        self.run.setEnabled(False)
        self.save.setEnabled(False)
        self.valid = False
        self.status.setText('正在采样与提取等值面…')
        self.stop = Event()
        self.cancel.show()
        thick = (self.bottom.value(),self.top.value() if self.gradient.isChecked() else self.bottom.value()) if mm else None
        self.job = self.pool.submit(prepare,path,int(self.res.value()),int(self.count.value()),
            self.kind.currentIndex(),wall,low,high,self.shell.value(),compare,self.size.value(),thick,self.scale.isChecked(),self.stop,pair,zero,int(self.seed.value()),art=art,diameter=self.diameter.value(),target=int(self.density.value()),
            iterations=int(self.rounds.value()) if self.weave.currentIndex()==0 else 0,cancel=self.stop)

    def tick(self):
        if self.job and self.job.done():
            job,self.job = self.job,None
            self.cancel.hide()
            self.art_demo.setEnabled(True)
            self.spin_demo.setEnabled(True)
            self.demo.setEnabled(True)
            self.params.setEnabled(True)
            if self.embedded:
                self.preset_bar.setEnabled(True)
            self.run.setEnabled(True)
            try:
                meshes,self.volume,period,h = job.result()
                if self.stop.is_set():
                    self.status.setText('已取消')
                    return
                self.names = self.pending
                self.display(meshes)
                if hasattr(meshes[0],'rods'):
                    m = meshes[0]
                    a,b,v = m.before
                    c,d,w = m.after
                    self.status.setText(f'六边形 {a/b:.1%} → {c/d:.1%}\n边长变异 {v:.1%} → {w:.1%} · 排除边界孔')
                    self.readout.setText(f'杆网连通块 {m.components} · '+('存在独立网片' if m.components>1 else '仅供观察'))
                    return
                self.readout.setText('橙色为材料截面，空白为孔隙')
                term = '特征波长' if self.names[0].startswith('Spinodoid') else '周期'
                self.status.setText(f'{term} {period:.2f} mm   ·   网格 {h:.3f} mm\n阈值无单位，薄壁请提高采样精度复核。')
            except Exception as e:
                self.status.setText('生成失败，旧视图未更新。'+str(e)[:150])
        if self.rows and self.spin.isChecked() and not self.isMinimized() and (not self.embedded or self.isVisible()):
            self.camera.Azimuth(.26)
            self.win.Render()

    def display(self,meshes):
        for r,*_ in self.rows:
            self.win.RemoveRenderer(r)
        self.rows = []
        self.camera = vtk.vtkCamera()
        self.camera.ParallelProjectionOn()
        for i,m in enumerate(meshes):
            r = vtk.vtkRenderer()
            self.win.AddRenderer(r)
            r.SetActiveCamera(self.camera)
            r.SetBackground(*((.085,.105,.135) if self.embedded else (.095,.115,.14)))
            r.UseFXAAOn()
            if len(meshes)==2:
                r.SetViewport(i*.5+.001,0,(i+1)*.5-.001,1)
            elif len(meshes)>1:
                x,y = i%3/3,(1-i//3)/2
                r.SetViewport(x+.001,y+.001,x+1/3-.001,y+.499)
            mapper = vtk.vtkPolyDataMapper()
            mapper.ScalarVisibilityOff()
            mapper.SetInputData(m.visual)
            actor = vtk.vtkActor()
            actor.SetMapper(mapper)
            prop = actor.GetProperty()
            prop.SetColor(*((.48,.77,.69) if '柱' in self.names[i] else (.51,.69,.86)))
            prop.SetAmbient(.16)
            prop.SetDiffuse(.82)
            if hasattr(m,'rods'):
                prop.SetColor(.97,.93,.84)
                prop.SetSpecular(.18)
                prop.SetSpecularPower(18)
                prop.SetInterpolationToPhong()
                prop.SetAmbient(.24)
            if '零' in self.names[i]:
                prop.SetColor(.91,.8,.52)
            r.AddActor(actor)
            mapper.cap = overlay(r,(1,.49,.09))
            mapper.marker = overlay(r,(1,.23,.12))
            text = vtk.vtkTextActor()
            text.SetInput(self.names[i].split(' ·')[0].replace('→','->').replace(' 旋节型','') + ('   NETWORK' if '柱' in self.names[i] else '   HONEYCOMB' if getattr(m,'rounds',0) else '   DUAL MESH' if hasattr(m,'rods') else '   F = 0' if '零' in self.names[i] else '   SHEET'))
            text.SetPosition(15,16)
            text.GetTextProperty().SetFontSize(15 if self.embedded else 16)
            if self.embedded:
                text.GetTextProperty().SetColor(.79,.83,.89)
            r.AddViewProp(text)
            self.rows.append((r,m,mapper))
        self.probe.setChecked(False)
        self.probe.setEnabled(any(m.sheet for m in meshes))
        self.valid = True
        self.pick.clear()
        self.pick.addItems(self.names)
        self.reset()
        self.clip()

    def reset(self):
        if not self.rows:
            return
        bounds = np.array([m.bounds for _,m,_ in self.rows])
        self.lo,self.hi = bounds[:,0].min(0),bounds[:,1].max(0)
        c = (self.lo+self.hi)/2
        d = max(self.hi-self.lo)
        self.camera.SetFocalPoint(*c)
        self.camera.SetPosition(*(c+d*np.array([3,-2,2])))
        if len(self.rows)==2:
            self.camera.SetPosition(*(c+d*np.array([2,-2,4])))
        self.camera.SetViewUp(0,0,1)
        width,height = self.win.GetSize()
        aspect = width/max(height,1)*(.5 if len(self.rows)==2 else 2/3 if len(self.rows)>1 else 1)
        if self.embedded:
            self.camera.SetParallelScale(parallel_fit_scale(np.array((self.lo,self.hi)),self.camera,aspect,fill=.83,rotate=self.spin.isChecked()))
        else:
            self.camera.SetParallelScale(max(.89,.77/max(aspect,.1))*d)
            if np.min(self.hi-self.lo)<.3*d and len(self.rows)==1:
                self.camera.Zoom(1.45)
        self.camera.SetClippingRange(.01*d,9*d)
        self.win.Render()

    def clip(self):
        v = self.cut.value()
        self.cutLabel.setText(f'剖切    {v}%    ·    仅影响显示')
        for _,m,mapper in self.rows:
            mapper.cap.VisibilityOff()
            mapper.marker.VisibilityOff()
            mapper.RemoveAllClippingPlanes()
            if v<100:
                plane = vtk.vtkPlane()
                axis = [2,0,1][self.axis.currentIndex()]
                plane.SetNormal(*(-np.eye(3)[axis]))
                plane.SetOrigin(*(self.lo+(self.hi-self.lo)*v/100))
                mapper.AddClippingPlane(plane)
                if hasattr(m,'faces'):
                    mapper.cap.GetMapper().SetInputData(section(m,axis,plane.GetOrigin()[axis]))
                    mapper.cap.VisibilityOn()
        self.win.Render()

    def stats(self,i):
        if i<0:
            return
        m = self.rows[i][1]
        self.save.setEnabled(self.valid and m.is_volume)
        if hasattr(m,'rods'):
            a,b,v = m.before
            c,d,w = m.after
            self.info.setText(f'内部六边形 {c}/{d} · {c/d:.1%}\n网边长度变异系数 {w:.1%}\n{m.rods:,} 根圆杆 · 节点未融合，禁止导出')
            return
        if not hasattr(m,'faces'):
            self.info.setText('F = 0 数学曲面 · 无材料体积，禁止实体导出')
            return
        ratio = m.volume/self.volume
        self.info.setText(f'{len(m.faces):,} 面   ·   '+(f'封闭   {m.volume:,.1f} mm³\n材料 {ratio:.1%}   ·   孔隙 / 同材减重 {1-ratio:.1%}' if m.is_volume else '非有效实体，禁止导出'))

        parts = str(m.parts) if m.parts is not None else '大网格未统计'
        self.info.setText(self.info.text()+f'\n异常边 {m.bad} · 退化面 {m.flat} · 连通块 {parts}')

    def export(self):
        path,_ = QFileDialog.getSaveFileName(self,'导出到新文件','TPMS.stl','STL (*.stl)')
        if path:
            try:
                export_checked(self.rows[self.pick.currentIndex()][1],path)
                self.status.setText('导出完成，STL 已回读检查')
            except FileExistsError:
                QMessageBox.warning(self,'保护原件','请选择尚不存在的新文件名')
            except Exception as e:
                QMessageBox.warning(self,'导出失败',str(e))

    def closeEvent(self,event):
        if self.job:
            self.stop.set()
        self.timer.stop()
        self.pool.shutdown(wait=False)
        self.view.Finalize()
        super().closeEvent(event)

STYLE = """
QWidget {background:#1e242c;color:#e5ebf0;font:14px 'Microsoft YaHei UI'}
QScrollArea {border:none}
QPushButton,QComboBox,QDoubleSpinBox {background:#2b343e;padding:5px;border:1px solid #414e5b;border-radius:4px}
QPushButton:hover,QComboBox:focus {border-color:#80c7b3}
QPushButton#primary:enabled {background:#80c7b3;color:#122529;font-weight:600}
QWidget:disabled {color:#80909d}
QLabel {padding:2px}
"""
if __name__=='__main__':
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    window = Lab()
    window.show()
    sys.exit(app.exec())
