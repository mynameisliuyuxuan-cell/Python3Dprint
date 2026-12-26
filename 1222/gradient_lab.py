"""PyCharm 直接运行。与 1215 共用基础网格工具。"""
import sys,csv
from concurrent.futures import ThreadPoolExecutor
from PyQt6.QtWidgets import (QMainWindow,QApplication,QWidget,QHBoxLayout,QVBoxLayout,
    QFormLayout,QComboBox,QDoubleSpinBox,QLabel,QPushButton,QScrollArea,QSlider,
    QCheckBox,QFileDialog,QTabWidget,QListWidget,QLineEdit)
from PyQt6.QtCore import QTimer,Qt,QEvent
from PyQt6.QtGui import QPainter,QPen,QColor
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
from graded import (vtk,np,Path,DEFAULT,KINDS,SHAPES,MODES,CURVES,generate,measure,
                    sample,local_void,export_checked,compute,solve)
from tpms_lab import STYLE,parallel_fit_scale
from pins import pin
from edges import cap_actor,cut_face

class Chart(QWidget):
    values = ()
    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor('#b7c8dc'))
        p.drawText(4,15,'截面孔隙率   100%')
        p.drawText(4,self.height()-4,'0%                                      Z →')
        w,h = self.width()-12,self.height()-40
        p.drawRect(5,21,w,h)
        p.setPen(QPen(QColor('#80c7b3'),2))
        if len(self.values)>1:
            z0,z1 = self.values[0][0],self.values[-1][0]
            prev = None
            for z,_,v in self.values:
                pt = (int(5+w*(z-z0)/(z1-z0)),int(21+h*(1-v)))
                if prev:
                    p.drawLine(*prev,*pt)
                prev = pt

def batch(opt):
    data = compute(opt)
    rows = []
    base = data.thickness
    for factor in (.75,1,1.25,1.5):
        data.thickness = base*factor
        m = solve(data)
        rows.append((factor,*m.span,m.is_volume,m.volume if m.is_volume else '',m.pore if m.is_volume else '',m.parts,m.warning))
        del m
    return rows

from painting import PaintTools,Curve,guide

class Studio(PaintTools,QMainWindow):
    def __init__(self, parent=None, *, initial=True):
        super().__init__(parent)
        self.embedded = parent is not None
        if self.embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
        self.setWindowTitle('1222   /   梯度多孔结构实验室')
        self.resize(1360,860)
        self.pool = ThreadPoolExecutor(1)
        self.job = self.file = None
        self.rows,self.brushes = [],[]
        self.history,self.future,self.trace = [],[],[]
        self.painting = False
        self.guides = []
        self.pins = []
        self.valid = False
        root = QWidget()
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        if self.embedded:
            lay.setContentsMargins(8,6,8,8)
            lay.setSpacing(10)
        left = QVBoxLayout()
        lay.addLayout(left,1)
        presets = QHBoxLayout()
        left.addLayout(presets)
        def button(layout,label,slot):
            b = QPushButton(label)
            layout.addWidget(b)
            b.clicked.connect(slot)
            return b
        self.bar = QWidget()
        presets.addWidget(self.bar)
        actions = QHBoxLayout(self.bar)
        actions.setContentsMargins(0,0,0,0)
        presets_list = ['线性对照','径向球体','外密内疏猫','圆环映射','局部加强','双结构过渡']
        if self.embedded:
            actions.addWidget(QLabel('结构预设'))
            selection = QComboBox()
            selection.addItems(presets_list)
            selection.setToolTip('选择示例将替换当前参数；点击应用才生成。')
            actions.addWidget(selection,1)
            button(actions,'应用预设',lambda _:self.preset(selection.currentIndex()))
            actions.addStretch(1)
            self.preset_choice = selection
        else:
            for i,text in enumerate(presets_list):
                button(actions,text,lambda _,j=i:self.preset(j))
        self.view = QVTKRenderWindowInteractor(root)
        left.addWidget(self.view,1)
        self.win = self.view.GetRenderWindow()
        self.win.SetMultiSamples(0)
        self.view.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())
        line = QHBoxLayout()
        left.addLayout(line)
        self.axis = QComboBox()
        self.axis.addItems(['Z 剖切','X 剖切','Y 剖切'])
        line.addWidget(self.axis)
        self.cut = QSlider(Qt.Orientation.Horizontal)
        self.cut.setRange(1,100)
        self.cut.setValue(100)
        line.addWidget(self.cut,1)
        self.caption = QLabel()
        line.addWidget(self.caption)
        if self.embedded:
            line = QHBoxLayout()
            left.addLayout(line)
        self.color = QCheckBox('色谱')
        self.color.setChecked(True)
        line.addWidget(self.color)
        self.cap = QCheckBox('金色实体截面')
        self.cap.setChecked(True)
        self.cap.toggled.connect(self.clip)
        line.addWidget(self.cap)
        self.cut.valueChanged.connect(self.clip)
        self.axis.currentIndexChanged.connect(self.clip)
        self.color.toggled.connect(self.clip)
        self.flat = QCheckBox('截面独显')
        line.addWidget(self.flat)
        self.flat.toggled.connect(self.flat_view)
        button(line,'适应视图',self.fit)
        self.readout = QLabel('左键旋转  ·  滚轮缩放  ·  右侧切换测厚或局部画笔')
        left.addWidget(self.readout)
        right = QWidget()
        right.setFixedWidth(362)
        lay.addWidget(right)
        col = QVBoxLayout(right)
        col.setContentsMargins(4,0,4,0)
        self.tabs = QTabWidget()
        if self.embedded:
            self.tabs.setObjectName('inspectorTabs')
        col.addWidget(self.tabs,1)
        def page(name):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            widget = QWidget()
            scroll.setWidget(widget)
            self.tabs.addTab(scroll,name)
            form = QFormLayout(widget)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            if self.embedded:
                form.setContentsMargins(10,8,10,10)
                form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
                form.setVerticalSpacing(5)
                form.setHorizontalSpacing(10)
            return form
        def heading(form,text):
            if self.embedded:
                h=QLabel(text)
                h.setObjectName('inspectorHeading')
                form.addRow(h)
                return h
        def combo(form,label,items,watch=True):
            w = QComboBox()
            w.addItems(items)
            form.addRow(label,w)
            if watch:
                w.currentIndexChanged.connect(self.dirty)
            return w
        def num(form,label,value,lo,hi,step=.1,watch=True):
            w = QDoubleSpinBox()
            w.setDecimals(0 if step==1 else 2)
            w.setRange(lo,hi)
            w.setSingleStep(step)
            w.setValue(value)
            form.addRow(label,w)
            if watch:
                w.valueChanged.connect(self.dirty)
            return w
        a = page('结构')
        self.a = a
        heading(a,'范围与曲面')
        self.shape = combo(a,'范围',SHAPES)
        self.openfile = button(a,'选择模型文件…',self.choose)
        self.kind = combo(a,'曲面',KINDS)
        self.mix_heading = heading(a,'双结构过渡')
        self.first = combo(a,'起点 A',KINDS[:3])
        self.second = combo(a,'终点 B',KINDS[:3])
        self.second.setCurrentIndex(1)
        self.mix_axis = combo(a,'过渡方向',MODES[1:])
        self.center = num(a,'中心 %',50,1,99,1)
        self.width_pct = num(a,'过渡带 %',50,1,100,1)
        self.smooth = combo(a,'过渡函数',['平滑','线性'])
        self.alpha_color = QCheckBox('显示 B 的权重 α')
        self.alpha_color.setChecked(True)
        self.alpha_color.toggled.connect(self.recolor)
        a.addRow(self.alpha_color)
        self.mix_note = QLabel('F = (1−α) A + α B\n绿色 A → 金色 B · 方向向量见梯度页')
        a.addRow(self.mix_note)
        heading(a,'尺寸与采样')
        self.dims = [num(a,key,v,2,1000,.5) for key,v in zip(['X 长 mm','Y 宽 mm','Z 高 mm'],DEFAULT['dims'])]
        self.pitch = num(a,'基准波长 mm',12,1,500)
        self.n = num(a,'长边格数',112,48,240,1)
        self.seed = num(a,'种子',1215,0,999999,1)
        heading(a,'求交与对照')
        self.compare = combo(a,'对照',['独立显示','均质 / 梯度','条带 / 圆环'])
        self.precise = QCheckBox('精细求交 · 保留孔口锐边')
        self.precise.setChecked(True)
        self.precise.toggled.connect(self.dirty)
        a.addRow(self.precise)
        self.clean = QCheckBox('过滤分离碎片（最多 1% 材料点）')
        self.clean.setChecked(True)
        self.clean.toggled.connect(self.dirty)
        a.addRow(self.clean)
        self.tip = QLabel()
        self.tip.setWordWrap(True)
        a.addRow(self.tip)
        b = page('梯度')
        self.b = b
        heading(b,'空间分布与壁厚')
        self.mode = combo(b,'空间分布',MODES)
        self.lo = num(b,'起点 mm',1,.05,50)
        self.hi = num(b,'终点 mm',2.6,.05,50)
        self.rev = QCheckBox('反转空间梯度')
        self.rev.toggled.connect(self.dirty)
        b.addRow(self.rev)
        self.vec = [num(b,'方向 '+s,1,-10,10) for s in 'XYZ']
        heading(b,'变化函数')
        self.curve = combo(b,'变化规律',CURVES)
        self.power = num(b,'幂指数',2,.1,10)
        self.knots = [num(b,f'位置 {i*25}%',v,0,1,.05) for i,v in enumerate(DEFAULT['knots'])]
        self.editor = Curve(self.knots)
        self.editor.setToolTip('横轴为归一化位置百分比，纵轴从起点到终点，拖动圆点改变权重')
        b.addRow(self.editor)
        heading(b,'高级控制')
        self.euclidean = QCheckBox('零曲面距离补偿 · 含圆环')
        self.euclidean.setToolTip('在映射后的三维空间内计算到离散零曲面的最近距离，增加计算时间')
        self.euclidean.toggled.connect(self.dirty)
        b.addRow(self.euclidean)
        self.stretch = num(b,'顶 / 底频率',1,.35,3,.05)
        self.stretch.setToolTip('只改变 Z 相位的空间频率。2 表示顶部 Z 周期约为底部一半。')
        self.inverse = QCheckBox('按目标孔隙率整体缩放壁厚')
        self.inverse.toggled.connect(self.dirty)
        b.addRow(self.inverse)
        self.target = num(b,'目标 %',70,15,95,1)
        c = page('局部')
        heading(c,'测量与局部画笔')
        self.action = combo(c,'左键',['旋转','点选测厚','添加强化 / 减薄点','连续涂抹'],False)
        self.sigma = num(c,'高斯 σ mm',4,.1,200,.5,False)
        self.value = num(c,'中心壁厚 mm',3,.05,50,.1,False)
        c.addRow(QLabel('在右侧结果或独立视图上点击蓝红曲面。\n添加多个点后，点击生成更新。'))
        heading(c,'已添加的局部区域')
        self.points = QListWidget()
        self.points.setMaximumHeight(116)
        c.addRow(self.points)
        self.radius_preview = QCheckBox('显示选中范围 · 1σ')
        self.radius_preview.setChecked(True)
        self.radius_preview.toggled.connect(self.draw_pins)
        c.addRow(self.radius_preview)
        self.undo = QPushButton('撤销一笔')
        self.redo = QPushButton('重做')
        self.undo.clicked.connect(lambda: self.restore(True))
        self.redo.clicked.connect(lambda: self.restore(False))
        c.addRow(self.undo,self.redo)
        self.update_history()
        self.points.currentRowChanged.connect(self.selected)
        self.visible_points = QCheckBox('显示编号 · 透视标记')
        self.visible_points.setChecked(True)
        self.visible_points.toggled.connect(self.draw_pins)
        c.addRow(self.visible_points)
        button(c,'应用参数到选中点',self.edit_point)
        button(c,'移除选中点',self.remove)
        button(c,'清除所有点',self.clear)
        d = page('数据')
        heading(d,'壁厚分析与云图')
        self.analyse = QCheckBox('生成时分析法向壁厚与偏差')
        self.analyse.toggled.connect(self.dirty)
        d.addRow(self.analyse)
        self.metric = combo(d,'云图',['设计壁厚','法向穿透','偏差 · 实测减设计'],False)
        self.metric.setEnabled(False)
        self.metric.setToolTip('勾选生成时分析法向壁厚与偏差，并成功生成后可查看不同云图。')
        self.metric.currentIndexChanged.connect(self.change_map)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        d.addRow(self.summary)
        heading(d,'截面数据与导出')
        self.chart = Chart()
        self.chart.setFixedHeight(160)
        d.addRow(self.chart)
        d.addRow(QLabel('单模型或右侧模型 · 按网格截面估算'))
        self.csv = button(d,'导出 Z 截面 CSV',self.profile)
        self.batch = button(d,'四档壁厚实验并保存 CSV',self.batch_start)
        d.addRow(QLabel('按输入壁厚 × 0.75 / 1 / 1.25 / 1.5\n批量实验不使用孔隙率反求。'))
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName('inspectorStatus')
        if self.embedded:
            status_scroll = QScrollArea()
            status_scroll.setWidgetResizable(True)
            status_scroll.setWidget(self.status)
            status_scroll.setFixedHeight(114)
            col.addWidget(status_scroll)
        else:
            col.addWidget(self.status)
        self.go = button(col,'生成结构',self.run)
        self.go.setObjectName('primary')
        if self.embedded:
            self.go.setMinimumHeight(34)
            self.go.setToolTip('生成或更新当前结构，同时检查封闭性。')
        self.save = button(col,'导出完整结果 STL',self.export)
        self.shape.currentIndexChanged.connect(lambda _:self.clear(reset=True))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(75)
        self.view.Initialize()
        self.view.installEventFilter(self)
        self.win.GetInteractor().AddObserver('LeftButtonPressEvent',self.clicked,1)
        if initial:
            self.preset(5 if '--mix' in sys.argv else 4 if '--local' in sys.argv else 0)

    def dirty(self,*_):
        if not hasattr(self,'save'):
            return
        self.valid = False
        self.save.setEnabled(False)
        self.chart.values = ()
        self.chart.update()
        self.csv.setEnabled(False)
        self.status.setText('参数已修改 · 重新生成后更新视图和统计')
        if self.embedded:
            self.status.adjustSize()
        s = self.shape.currentIndex()
        if self.mix_heading is not None:
            self.a.setRowVisible(self.mix_heading,self.kind.currentIndex()==7)
        for w in (self.first,self.second,self.mix_axis,self.center,self.width_pct,self.smooth,self.alpha_color,self.mix_note):
            self.a.setRowVisible(w,self.kind.currentIndex()==7)
        self.a.setRowVisible(self.precise,s not in (0,6))
        self.a.setRowVisible(self.openfile,s==3)
        self.a.setRowVisible(self.seed,self.kind.currentIndex()==6)
        for i,w in enumerate(self.dims):
            self.a.setRowVisible(w,s not in (2,3) and (s!=1 or i==0))
            labels = ['展开长','径向宽','高度'] if s in (4,5,6) else ['直径' if s==1 else 'X 长','Y 宽','Z 高']
            self.a.labelForField(w).setText(labels[i]+' mm')
        self.tip.setText('周向采用整数波数。展开长度决定中心圆周长。' if s>=4 else '红色薄、蓝色厚。色标为设计壁厚。均质对照取起点壁厚。')
        for w in self.vec:
            self.b.setRowVisible(w,self.mode.currentIndex()==4 or (self.kind.currentIndex()==7 and self.mix_axis.currentIndex()==3))
        self.b.setRowVisible(self.power,self.curve.currentIndex()==2)
        self.b.setRowVisible(self.editor,self.curve.currentIndex()==3)
        for w in self.knots:
            self.b.setRowVisible(w,self.curve.currentIndex()==3)
        self.b.setRowVisible(self.target,self.inverse.isChecked())

    def draw_pins(self,*_):
        if not self.rows:
            return
        r = self.actors[-1][0]
        for actor in self.guides:
            r.RemoveActor(actor)
        self.guides.clear()
        for actor in self.pins:
            r.RemoveViewProp(actor)
        self.pins.clear()
        if self.visible_points.isChecked() and not self.flat.isChecked():
            planes = self.actors[-1][1].GetClippingPlanes()
            plane = planes.GetItem(0) if planes and planes.GetNumberOfItems() else None
            for i,(pt,sigma,_) in enumerate(self.brushes):
                pts = np.reshape(pt,(-1,3))
                visible = [q for q in pts if plane is None or plane.EvaluateFunction(q)>=-1e-6]
                if not visible:
                    continue
                active = i==self.points.currentRow()
                self.pins.extend(pin(r,visible[len(visible)//2],i+1,active))
                if len(pts)>1:
                    self.guides.append(guide(r,pts,sigma*.14,plane,False))
                if active and self.radius_preview.isChecked():
                    self.guides.append(guide(r,pts,sigma,plane,True))
            if self.trace:
                self.guides.append(guide(r,self.trace,self.sigma.value()*.18,plane,False))
        self.win.Render()

    def selected(self,i):
        if 0<=i<len(self.brushes):
            _,s,v = self.brushes[i]
            self.sigma.setValue(s)
            self.value.setValue(v)
        self.draw_pins()

    def point_label(self,i):
        pt,s,v = self.brushes[i]
        if np.ndim(pt)==2:
            return f"{i+1}   笔迹 {len(pt)} 点 · σ {s:g} → {v:g} mm"
        return f'{i+1}   '+', '.join(f'{x:.1f}' for x in pt)+f'   σ {s:g} → {v:g} mm'

    def edit_point(self):
        i = self.points.currentRow()
        if i>=0:
            self.checkpoint()
            self.brushes[i] = self.brushes[i][0],self.sigma.value(),self.value.value()
            self.points.item(i).setText(self.point_label(i))
            self.draw_pins()
            self.dirty()

    def clear(self,checked=False,reset=False):
        if reset:
            self.history.clear()
            self.future.clear()
            self.update_history()
        elif self.brushes:
            self.checkpoint()
        self.points.clear()
        self.brushes.clear()
        self.draw_pins()
        self.dirty()

    def remove(self):
        i = self.points.currentRow()
        if i>=0:
            self.checkpoint()
            self.brushes.pop(i)
            self.points.takeItem(i)
            for j in range(len(self.brushes)):
                self.points.item(j).setText(self.point_label(j))
            self.selected(self.points.currentRow())
            self.dirty()

    def choose(self):
        path,_ = QFileDialog.getOpenFileName(self,'选择封闭模型','','模型 (*.obj *.stl)')
        if path:
            self.file = path
            self.openfile.setText(Path(path).name)
            self.clear(reset=True)

    def add(self,pt,sigma,value):
        self.checkpoint()
        self.brushes.append((tuple(pt),sigma,value))
        self.points.addItem(self.point_label(len(self.brushes)-1))
        self.points.setCurrentRow(len(self.brushes)-1)
        self.dirty()
    def preset(self,i):
        self.flat.setChecked(False)
        self.clear(reset=True)
        self.clean.setChecked(True)
        if i==5:
            self.shape.setCurrentIndex(0)
            self.compare.setCurrentIndex(0)
            self.kind.setCurrentIndex(7)
            self.first.setCurrentIndex(0)
            self.second.setCurrentIndex(1)
            self.mix_axis.setCurrentIndex(0)
            self.center.setValue(50)
            self.width_pct.setValue(50)
            self.smooth.setCurrentIndex(0)
            self.alpha_color.setChecked(True)
            self.mode.setCurrentIndex(0)
            self.inverse.setChecked(False)
            self.action.setCurrentIndex(0)
            self.stretch.setValue(1)
            for spin,value in zip(self.dims,(72,24,24)):
                spin.setValue(value)
            self.pitch.setValue(12)
            self.n.setValue(168)
            self.lo.setValue(1.4)
            self.cut.setValue(100)
            self.tabs.setCurrentIndex(0)
            self.run()
            return
        self.kind.setCurrentIndex(1)
        self.shape.setCurrentIndex([0,1,2,4,0][i])
        self.mode.setCurrentIndex([3,5,7,3,0][i])
        self.compare.setCurrentIndex([1,0,0,2,0][i])
        self.rev.setChecked(False)
        self.inverse.setChecked(False)
        self.action.setCurrentIndex(2 if i==4 else 0)
        self.curve.setCurrentIndex(0)
        self.stretch.setValue(1)
        for w,v in zip(self.dims,(144,12,12) if i==3 else DEFAULT['dims']):
            w.setValue(v)
        self.pitch.setValue(10 if i==2 else 12)
        self.n.setValue([112,112,144,192,112][i])
        self.lo.setValue(1.6 if i==3 else 1)
        self.hi.setValue(2.6)
        if i==4:
            self.add((10,0,0),9,3.5)
            self.add((-12,4,8),5,2.5)
        self.history.clear()
        self.update_history()
        self.axis.setCurrentIndex(1 if i in (0,2) else 0)
        self.cut.setValue([50,50,65,100,80][i])
        self.tabs.setCurrentIndex(2 if i==4 else 1)
        self.run()

    def options(self):
        return dict(start=self.first.currentIndex(),end=self.second.currentIndex(),
            axis=self.mix_axis.currentIndex()+1,center=self.center.value()/100,
            width=self.width_pct.value()/100,smooth=self.smooth.currentIndex()==0,
            euclidean=self.euclidean.isChecked(),analyse=self.analyse.isChecked(),precise=self.precise.isChecked(),clean=self.clean.isChecked(),shape=self.shape.currentIndex(),kind=self.kind.currentIndex(),
            dims=tuple(w.value() for w in self.dims),mode=self.mode.currentIndex(),
            direction=tuple(w.value() for w in self.vec),pitch=self.pitch.value(),n=int(self.n.value()),
            seed=int(self.seed.value()),lo=self.lo.value(),hi=self.hi.value(),reverse=self.rev.isChecked(),
            curve=self.curve.currentIndex(),power=self.power.value(),knots=tuple(w.value() for w in self.knots),
            stretch=self.stretch.value(),file=self.file,brushes=tuple(self.brushes))

    def busy(self,on):
        for w in (self.tabs,self.go,self.bar):
            w.setEnabled(not on)

    def run(self):
        self.dirty()
        self.readout.setText('计算完成前保留原图')
        self.busy(True)
        self.status.setText('正在计算场、提取曲面并检查封闭性…')
        self.output = None
        self.job = self.pool.submit(generate,self.options(),self.compare.currentIndex(),
            self.target.value()/100 if self.inverse.isChecked() else None)

    def poll(self):
        if not self.job or not self.job.done():
            return
        job,self.job = self.job,None
        self.busy(False)
        try:
            result = job.result()
            if self.output:
                self.write(self.output,['倍率','最小设计mm','最大设计mm','封闭','体积mm3','孔隙率0-1','连通块','采样风险'],result)
                return
            self.show_rows(result)
        except Exception as exc:
            self.status.setText('未更新 · '+str(exc)[:180])

    def show_rows(self,rows):
        self.guides.clear()
        self.pins.clear()
        self.win.GetRenderers().RemoveAllItems()
        self.rows = rows
        self.actors = []
        self.camera = vtk.vtkCamera()
        self.camera.ParallelProjectionOn()
        self.lut = lut = vtk.vtkColorTransferFunction()
        lo = min(m.span[0] for m in rows)
        hi = max(m.span[1] for m in rows)
        if hi-lo<.001:
            lo,hi = lo*.8,hi*1.2
        for f,rgb in [(0,(.94,.23,.18)),(.28,(1,.58,.23)),(.5,(.96,.9,.64)),(.74,(.28,.78,.87)),(1,(.12,.37,.96))]:
            lut.AddRGBPoint(lo+f*(hi-lo),*rgb)
        for i,m in enumerate(rows):
            r = vtk.vtkRenderer()
            self.win.AddRenderer(r)
            r.SetViewport(i/len(rows)+.001,0,(i+1)/len(rows)-.001,1)
            r.SetBackground(.085,.105,.135)
            r.UseFXAAOn()
            mapper = vtk.vtkPolyDataMapper()
            mapper.SetInputData(m.visual)
            mapper.cap = cap_actor(r)
            mapper.SetLookupTable(lut)
            mapper.UseLookupTableScalarRangeOn()
            actor = vtk.vtkActor()
            actor.SetMapper(mapper)
            actor.GetProperty().SetAmbient(.26)
            actor.GetProperty().SetDiffuse(.74)
            actor.GetProperty().SetColor(.58,.79,.74)
            r.AddActor(actor)
            mapper.body = actor
            cam = vtk.vtkCamera() if self.compare.currentIndex()==2 else self.camera
            r.SetActiveCamera(cam)
            label = vtk.vtkTextActor()
            name = ('STRIP','RING')[i] if self.compare.currentIndex()==2 else ('UNIFORM' if i<len(rows)-1 else 'RESULT')
            label.SetInput(name+('   |   '+f'{m.pore:.1%} void' if m.is_volume else '   |   CHECK MESH'))
            label.GetTextProperty().SetFontSize(15 if self.embedded else 17)
            if self.embedded:
                label.GetTextProperty().SetColor(.79,.83,.89)
            label.SetPosition(15,16)
            r.AddViewProp(label)
            self.actors.append((r,mapper))
        legend = vtk.vtkScalarBarActor()
        legend.SetLookupTable(lut)
        legend.SetTitle('t (mm)')
        legend.SetNumberOfLabels(5)
        legend.SetLabelFormat('%.2f')
        legend.SetWidth(.15 if len(rows)>1 else .09)
        legend.SetHeight(.38)
        legend.SetPosition(.84 if len(rows)>1 else .90,.06)
        legend.SetMaximumWidthInPixels(110)
        legend.PickableOff()
        r.AddViewProp(legend)
        self.legend = legend
        self.metric.blockSignals(True)
        self.metric.setCurrentIndex(0)
        self.metric.blockSignals(False)
        self.metric.setEnabled(hasattr(m,'mae'))
        self.summary.setText((f'右侧结果 · 有效顶点 {m.coverage:.1%}\n平均绝对偏差 {m.mae:.3f} mm\n有效点中 ±0.1 mm 内 {m.match:.1%}\n灰色为无可靠交点，色阶在 95 分位饱和。' if hasattr(m,'mae') else '勾选分析后重新生成，可切换云图。'))
        self.fit()
        self.clip()
        self.valid = True
        self.save.setEnabled(bool(m.is_volume))
        self.csv.setEnabled(True)
        self.chart.values = m.profile
        self.chart.update()
        msg = [f'设计壁厚 {m.span[0]:.2f}–{m.span[1]:.2f} mm · 格距 {m.samples[2]:.3f}']
        msg.append(m.detail)
        if m.removed and not hasattr(m,'trim'):
            msg.append(f'过滤分离材料点 {m.removed:.3%}')
        if m.turns:
            msg.append(f'展开长边 {m.turns} 个整周期')
        if m.is_volume:
            msg.append(f'封闭 · {m.volume:,.1f} mm³ · 孔隙率 {m.pore:.2%}')
            msg.append(f'同材减重 {m.pore:.2%} · 连通块 {m.parts if m.parts else "未统计"}')
        else:
            msg.append('网格异常，禁止导出 · 请调整精度')
        if len(rows)>1 and all(q.is_volume for q in rows):
            msg.append(f'相对左侧用料变化 {m.volume/rows[0].volume-1:+.1%}')
        if self.inverse.isChecked():
            msg.append(f'倍率 {m.factor:.3f} · {m.steps} 轮 · 偏差 {100*m.deviation:+.3f} 百分点')
        if any(q.warning for q in rows):
            msg.append('薄壁或周期采样不足，请提高格数复核')
        self.status.setText('\n'.join(msg))
        if not self.flat.isChecked():
            self.readout.setText('红薄蓝厚 · 设计值 mm   |   点击测量请在「局部」切换左键')

        if m.alpha is not None:
            self.recolor()

    def recolor(self):
        if self.rows and self.rows[-1].alpha is not None:
            self.change_map(self.metric.currentIndex())

    def change_map(self,index):
        if not self.rows:
            return
        self.flat.setChecked(False)
        self.color.setChecked(True)
        lut = self.lut
        if index:
            lut = vtk.vtkColorTransferFunction()
            lut.SetNanColor(.45,.45,.45)
            limit = max(.01,max(m.p95 for m in self.rows))
            if index==2:
                lut.AddRGBPoint(-limit,.1,.45,.95)
                lut.AddRGBPoint(0,1,.98,.88)
                lut.AddRGBPoint(limit,.95,.2,.1)
            else:
                lut.AddRGBPoint(0,.9,.14,.06)
                lut.AddRGBPoint(.5*max(m.span[1] for m in self.rows),1,.94,.65)
                lut.AddRGBPoint(max(m.span[1] for m in self.rows)+limit,.12,.4,.98)
        if index==0 and self.alpha_color.isChecked() and self.rows[-1].alpha is not None:
            index = 3
            lut = vtk.vtkColorTransferFunction()
            lut.AddRGBPoint(0,.12,.76,.65)
            lut.AddRGBPoint(.5,.93,.91,.75)
            lut.AddRGBPoint(1,1,.64,.11)
        for m,(_,mapper) in zip(self.rows,self.actors):
            m.visual.GetPointData().SetActiveScalars(['design_mm','ray_mm','error_mm','alpha'][index])
            mapper.SetLookupTable(lut)
        self.legend.SetTitle(['t (mm)','ray (mm)','err (mm)','alpha'][index])
        self.legend.SetLookupTable(lut)
        self.readout.setText(['红薄蓝厚 · 设计值','沿网格顶点法向穿透 · 灰色未测','蓝色偏薄，红色偏厚 · 灰色未测','结构权重 α · 绿色 A → 金色 B · 色彩与壁厚独立'][index])
        self.win.Render()

    def flat_view(self,on):
        if on and self.cut.value()==100:
            self.cut.setValue(50)
        self.cap.setEnabled(not on)
        self.color.setEnabled(not on)
        if self.embedded:
            hint = '关闭截面独显后可调' if on else ''
            self.cap.setToolTip(hint)
            self.color.setToolTip(hint)
        self.clip()
        self.fit()

    def _fit_scales(self,width,height):
        # Fit by common camera so comparison maintains a common physical scale.
        result = {}
        aspect = width/max(height,1)/len(self.rows)
        for m,(r,_) in zip(self.rows,getattr(self,'actors',[])):
            cam = r.GetActiveCamera()
            scale = parallel_fit_scale(m.bounds,cam,aspect,fill=.80)
            result[cam] = max(scale,result.get(cam,0))
        return result

    def eventFilter(self,obj,event):
        if self.embedded and obj is self.view and event.type()==QEvent.Type.Resize and self.rows:
            old,new = event.oldSize(),event.size()
            if min(old.width(),old.height(),new.width(),new.height())>0:
                before = self._fit_scales(old.width(),old.height())
                after = self._fit_scales(new.width(),new.height())
                for cam,scale in after.items():
                    cam.SetParallelScale(cam.GetParallelScale()*scale/before[cam])
        return super().eventFilter(obj,event)

    def fit(self):
        width,height = self.win.GetSize()
        for m,(r,_) in zip(self.rows,getattr(self,'actors',[])):
            cam = r.GetActiveCamera()
            size = np.ptp(m.bounds,axis=0)
            d = size.max()
            cam.SetFocalPoint(0,0,0)
            cam.SetPosition(*(d*np.array([3,.7,1.6] if size[1]>size[0]*1.5 else [.45,-3,2.5])))
            if self.compare.currentIndex()==1 and self.axis.currentIndex()==1 and self.cut.value()<100:
                cam.SetPosition(*(d*np.array([3,-1.2,.72])))
            cam.SetViewUp(0,0,1)
            aspect = width/max(height,1)/len(self.rows)
            cam.SetParallelScale(max(.54*d if size[1]>size[0]*1.5 else .69*d,.84*d/max(.1,aspect)))
            if self.flat.isChecked():
                axis = [2,0,1][self.axis.currentIndex()]
                cam.SetPosition(*(np.eye(3)[axis]*d*3))
                cam.SetViewUp(*(np.eye(3)[1 if axis==2 else 2]))
                span = np.delete(size,axis)
                cam.SetParallelScale(.56*max(span[1],span[0]/max(.1,aspect)))
            cam.SetClippingRange(.05*d,9*d)
        if self.embedded:
            for camera,scale in self._fit_scales(width,height).items():
                camera.SetParallelScale(scale)
        self.win.Render()

    def clip(self):
        frac = self.cut.value()/100
        self.caption.setText(f'{frac:.0%}')
        if not self.rows:
            return
        flat = self.flat.isChecked()
        self.legend.SetVisibility(self.color.isChecked() and not flat)
        areas = []
        for m,(_,mapper) in zip(self.rows,self.actors):
            mapper.body.SetVisibility(not flat)
            mapper.SetScalarVisibility(self.color.isChecked())
            mapper.cap.VisibilityOff()
            mapper.RemoveAllClippingPlanes()
            if frac<1:
                axis = [2,0,1][self.axis.currentIndex()]
                plane = vtk.vtkPlane()
                plane.SetOrigin(*(m.bounds[0]+np.ptp(m.bounds,axis=0)*frac))
                plane.SetNormal(*((1 if axis==1 else -1)*np.eye(3)[axis]))
                mapper.AddClippingPlane(plane)
                if (flat or self.cap.isChecked()) and m.is_volume:
                    section = cut_face(m,plane)
                    if section is not None:
                        mapper.cap.GetMapper().SetInputData(section)
                        mapper.cap.VisibilityOn()
                        if flat:
                            area = vtk.vtkMassProperties()
                            area.SetInputData(section)
                            area.Update()
                            areas.append(f'{area.GetSurfaceArea():.2f}')
        self.draw_pins()
        if flat:
            self.fit()
            self.readout.setText('金色为截面材料 · 面积 mm²   '+' / '.join(areas) if len(areas)==len(self.rows) else '该位置无完整截面，请移动滑块')
        else:
            self.win.Render()

    def clicked(self,iren,event):
        if self.flat.isChecked() or not self.action.currentIndex() or self.job or not self.rows:
            return
        x,y = iren.GetEventPosition()
        r = iren.FindPokedRenderer(x,y)
        if r!=self.actors[-1][0]:
            self.readout.setText('请点右侧结果')
            return
        picker = vtk.vtkCellPicker()
        picker.SetTolerance(.0001)
        cap = self.actors[-1][1].cap
        cap.SetPickable(self.action.currentIndex()>=2)
        try:
            picked = picker.Pick(x,y,0,r)
        finally:
            cap.PickableOff()
        if not picked or picker.GetCellId()<0:
            self.readout.setText('请点击实体表面或金色截面添加点')
            return
        point = picker.GetPickPosition()
        m = self.rows[-1]
        if self.action.currentIndex()==3:
            self.stroke_sample(point)
            return
        if self.action.currentIndex()==2:
            self.add(point,self.sigma.value(),self.value.value())
            self.readout.setText(f'已添加 {len(self.brushes)} 个点 · 点击生成生效')
            return
        design = sample(m,[point])[0]
        try:
            value = f'{measure(m,picker.GetCellId(),point)[0]:.3f} mm'
        except ValueError as exc:
            value = str(exc)
        radius = self.sigma.value()
        porosity = local_void(m,point,radius)
        suffix = f'半径 {radius:g} mm 内孔隙 {porosity:.1%}' if porosity is not None else '附近无采样点'
        prefix = f'α {sample(m,[point],m.alpha)[0]:.2f}  |  ' if m.alpha is not None else ''
        self.readout.setText(prefix+f'设计 {design:.3f} mm  |  法向穿透 {value}  |  '+suffix)

    def write(self,path,header,rows):
        with open(path,'x',encoding='utf-8-sig',newline='') as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
        self.readout.setText('已保存 '+path)

    def filename(self,ext):
        name,_ = QFileDialog.getSaveFileName(self,'另存为新文件','gradient.'+ext,'文件 (*.'+ext+')')
        if name and Path(name).exists():
            self.readout.setText('保护原文件，请使用新文件名')
            return ''
        return name

    def batch_start(self):
        name = self.filename('csv')
        if name:
            self.output = name
            self.busy(True)
            self.readout.setText('正在计算四档实验…')
            self.job = self.pool.submit(batch,self.options())

    def profile(self):
        path = self.filename('csv')
        if path:
            try:
                self.write(path,['Z mm','截面平均设计厚度 mm','截面孔隙率0-1'],self.rows[-1].profile)
            except Exception as e:
                self.readout.setText(str(e))

    def export(self):
        if self.valid and not self.job:
            path = self.filename('stl')
            if path:
                try:
                    export_checked(self.rows[-1],path)
                    self.readout.setText('STL 回读通过 · '+path)
                except Exception as e:
                    self.readout.setText('未通过 · '+str(e))

    def closeEvent(self,event):
        self.timer.stop()
        self.pool.shutdown(wait=False)
        self.view.Finalize()
        super().closeEvent(event)

if __name__=='__main__':
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    lab = Studio()
    lab.show()
    sys.exit(app.exec())
