"""Practical mesh preparation: persistent inputs, precise transforms and cutters."""
from copy import deepcopy
from pathlib import Path
import sys
import numpy as np
import trimesh
import vtk
from PyQt6.QtCore import QSignalBlocker, QTimer, Qt
from PyQt6.QtGui import QAction, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QListWidget, QMessageBox, QScrollArea, QStackedWidget, QTabWidget,
    QVBoxLayout, QWidget)
from editor_base_1208 import ModelEditor as BaseEditor, fresh_state
from numeric_field_1208 import NumberField
import mesh_tools_1208 as geometry

HERE = Path(__file__).resolve().parent


class ModelEditor(BaseEditor):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('3D 打印查看器 · 模型加工')
        self.render_window.SetMultiSamples(0)
        self.renderer.SetUseDepthPeeling(True)
        self.renderer.SetMaximumNumberOfPeels(64)
        self.renderer.SetOcclusionRatio(.1)
        self.selection_filter = vtk.vtkOutlineFilter()
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputConnection(self.selection_filter.GetOutputPort())
        self.selection_actor = vtk.vtkActor()
        self.selection_actor.SetMapper(mapper)
        self.selection_actor.GetProperty().SetColor(.75, .80, .84)
        self.selection_actor.GetProperty().SetLineWidth(1.3)
        self.selection_actor.PickableOff()
        self.renderer.AddActor(self.selection_actor)
        self.selection_actor.VisibilityOff()
        self.tool_silhouettes = {}
        for key in ('A','B'):
            silhouette = vtk.vtkPolyDataSilhouette()
            silhouette.SetCamera(self.renderer.GetActiveCamera())
            silhouette.SetEnableFeatureAngle(True)
            silhouette.SetFeatureAngle(35)
            self.tool_silhouettes[key] = silhouette
        self.renderer.GetActiveCamera().ParallelProjectionOn()
        self.viewport.GetRenderWindow().GetInteractor().AddObserver('LeftButtonPressEvent', self.pick_object)
        menu = self.menuBar().addMenu('工程')
        for title, shortcut, callback in (('新建工程', 'Ctrl+N', self.new_project),
                ('打开工程', 'Ctrl+Shift+O', self.open_project), ('保存工程', 'Ctrl+S', self.save_project),
                ('另存工程', 'Ctrl+Shift+S', lambda: self.save_project(True)),
                ('撤销', 'Ctrl+Z', self.undo), ('重做', 'Ctrl+Shift+Z', self.redo),
                ('安装板打孔示例', '', self.mount_demo), ('相交方块示例', '', self.demo)):
            action = QAction(title, self)
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(callback)
            menu.addAction(action)
        library = menu.addMenu('实用测试模型')
        for path in sorted((HERE/'samples'/'实用测试模型').glob('*/*.meshwork')):
            action = library.addAction(path.stem)
            action.triggered.connect(lambda checked=False,p=path:self.open_test_model(p))
        self.focus_shortcut = QShortcut(QKeySequence('F'), self)
        self.focus_shortcut.activated.connect(self.frame_editor)
        self.setStyleSheet(self.styleSheet() + '''
            QWidget#numberField {background:#292f38; border:1px solid #465160; border-radius:4px;}
            QWidget#numberField:focus-within {border-color:#9bc8b7;}
            QLabel#fixedUnit {color:#b3bdc9; background:transparent; padding:0 6px;}
            QToolButton#stepButton {border:0; border-left:1px solid #465160;
                border-radius:0; color:#edf2f5; background:#343e4b; padding:0; font-size:17px;}
            QToolButton#stepButton:hover {background:#4b5e6c;}
            QToolButton#stepButton:pressed {background:#25392f;}
            QListWidget#objectList {padding:2px; background:#181d24;}
            QListWidget#objectList::item {padding:5px 8px;}
        ''')
        self.object_list.setFixedHeight(sum(self.object_list.sizeHintForRow(i) for i in range(3))+8)
        self.refresh_editor()
        from final_ui_1208 import install
        install(self)

    def page(self):
        scroll = QScrollArea()
        scroll.setObjectName('parameterScroll')
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        body.setObjectName('workspacePage')
        layout = QVBoxLayout(body)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        scroll.setWidget(body)
        return scroll, layout

    def build_editor(self):
        self.history, self.redo_stack = [], []
        self.dirty, self.project_path = False, None
        self.result_title, self.job_kind = '', ''
        self.result_target, self.job_target = 'A', 'A'
        self._restoring = False
        self.auto_timer = QTimer(self)
        self.auto_timer.setSingleShot(True)
        self.auto_timer.setInterval(450)
        self.auto_timer.timeout.connect(self.auto_compute)
        self.edit_panel = QWidget()
        outer = QVBoxLayout(self.edit_panel)
        outer.setContentsMargins(12, 8, 12, 8)
        outer.setSpacing(8)
        row = QHBoxLayout()
        self.button(row, '载入主体 A', lambda: self.import_slot('A'))
        self.button(row, '载入工具 B', lambda: self.import_slot('B'))
        outer.addLayout(row)
        self.object_list = QListWidget()
        self.object_list.setObjectName('objectList')
        self.object_list.setFixedHeight(94)
        self.object_list.addItems(('A · 未载入', 'B · 未载入', '结果 · 尚未计算'))
        self.object_list.currentRowChanged.connect(self.object_selected)
        outer.addWidget(self.object_list)
        self.active = QComboBox()
        self.active.addItems(('A', 'B'))
        self.active.hide()
        self.active.currentIndexChanged.connect(self.select_slot)
        self.source_info = QLabel('载入 STL 后开始加工；文件坐标保留，按毫米解释')
        self.source_info.setProperty('textRole', 'secondary')
        self.source_info.setWordWrap(True)
        outer.addWidget(self.source_info)
        viewrow = QHBoxLayout()
        self.view_mode = QComboBox()
        self.view_mode.addItems(('加工预览', '输入模型与工具', '仅运算结果', '仅选中对象'))
        self.view_mode.currentIndexChanged.connect(self.update_visibility)
        viewrow.addWidget(self.view_mode, 1)
        self.button(viewrow, '适应视图', self.frame_editor)
        outer.addLayout(viewrow)
        self.inspector = QTabWidget()
        outer.addWidget(self.inspector, 1)
        transform_page, layout = self.page()
        self.transform_mode = QComboBox()
        self.transform_mode.addItems(('位置 · XY 中心 / Z 底面', '旋转 · 绕自身中心',
                                      '缩放 · 相对源模型', '目标尺寸 · 旋转前局部尺寸'))
        self.transform_mode.currentIndexChanged.connect(self.change_mode)
        layout.addWidget(self.transform_mode)
        self.transform_stack = QStackedWidget()
        self.fields, self.dimension_fields = {}, []
        for kind, unit, minimum, maximum, value in (('translation','mm',-1e6,1e6,0),
                ('rotation','°',-3600,3600,0), ('scale','×',.001,1000,1), ('dimension','mm',.01,1e6,1)):
            page = QWidget()
            form = QFormLayout(page)
            form.setContentsMargins(0, 4, 0, 4)
            form.setVerticalSpacing(8)
            controls = []
            for index, axis in enumerate('XYZ'):
                control = NumberField(value, minimum, maximum, unit,decimals=3 if kind=='scale' else 2)
                control.valueChanged.connect(lambda v, k=kind, i=index: self.transform_changed(k,i,v))
                form.addRow(axis, control)
                controls.append(control)
            if kind == 'dimension':
                self.dimension_fields = controls
            else:
                self.fields[kind] = controls
            self.transform_stack.addWidget(page)
        layout.addWidget(self.transform_stack)
        self.scale_link = QCheckBox('锁定比例（缩放 / 尺寸同时改变三轴）')
        self.scale_link.setChecked(True)
        layout.addWidget(self.scale_link)
        row = QHBoxLayout()
        row.addWidget(QLabel('调节步长'))
        self.step_choice = QComboBox()
        for step in (.01, .1, 1, 5, 10):
            self.step_choice.addItem(f'{step:g}', step)
        self.step_choice.setCurrentIndex(2)
        self.step_choice.currentIndexChanged.connect(self.update_steps)
        row.addWidget(self.step_choice, 1)
        layout.addLayout(row)
        self.transform_hint = QLabel('位置用包围盒 XY 中心、Z 最低点表示；± 和方向键按步长调节')
        self.transform_hint.setProperty('textRole','secondary')
        self.transform_hint.setWordWrap(True)
        layout.addWidget(self.transform_hint)
        row = QHBoxLayout()
        self.button(row,'重置变换',self.reset_transform)
        self.button(row,'居中落地',self.center_on_bed)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.button(row,'B 对齐 A 中心',lambda:self.align_b(False))
        self.button(row,'B 对齐 A 底面',lambda:self.align_b(True))
        layout.addLayout(row)
        self.button(layout,'删除选中对象',self.remove_selected)
        layout.addStretch()
        self.inspector.addTab(transform_page,'变换')

        boolean_page, layout = self.page()
        self.heading(layout,'主体 A + 工具 B → 加工预览')
        self.operation = QComboBox()
        for title, key in (('并集 · 合并 A 与 B','union'), ('差集 · 从 A 扣除 B','difference'),
                            ('差集 · 从 B 扣除 A','reverse'), ('交集 · 保留重叠部分','intersection')):
            self.operation.addItem(title,key)
        self.operation.setCurrentIndex(1)
        self.operation.currentIndexChanged.connect(self.invalidate_result)
        layout.addWidget(self.operation)
        self.auto_preview = QCheckBox('自动更新布尔预览（停止修改 0.45 秒后）')
        self.auto_preview.toggled.connect(self.queue_preview)
        layout.addWidget(self.auto_preview)
        self.boolean_button = self.button(layout,'计算 / 更新布尔预览',self.run_boolean,True)
        self.operands = QCheckBox('结果中显示输入轮廓')
        self.operands.setChecked(False)
        self.operands.toggled.connect(self.update_visibility)
        layout.addWidget(self.operands)
        self.heading(layout,'创建加工工具 B')
        self.primitive = QComboBox()
        self.primitive.addItems(('圆柱 · 打孔','长方体 · 裁切 / 开槽','球体 · 挖凹槽'))
        self.primitive.currentIndexChanged.connect(self.update_primitive)
        layout.addWidget(self.primitive)
        self.tool_form = QFormLayout()
        self.tool_diameter = NumberField(10,.1,10000,'mm')
        self.tool_height = NumberField(60,.1,10000,'mm')
        self.tool_width = NumberField(20,.1,10000,'mm')
        self.tool_depth = NumberField(20,.1,10000,'mm')
        for name, control in (('直径',self.tool_diameter),('高度',self.tool_height),
                              ('X 宽度',self.tool_width),('Y 宽度',self.tool_depth)):
            self.tool_form.addRow(name,control)
        layout.addLayout(self.tool_form)
        self.button(layout,'建立 / 替换工具 B',self.create_tool)
        self.update_primitive()
        tip = QLabel('工具放在 A 的中心。可在“变换”页选 B 精确定位、旋转；差集得到孔、槽或裁切面。')
        tip.setWordWrap(True)
        tip.setProperty('textRole','secondary')
        layout.addWidget(tip)
        layout.addStretch()
        self.inspector.addTab(boolean_page,'布尔加工')

        array_page, layout = self.page()
        self.array_kind = QComboBox()
        self.array_kind.addItems(('矩形阵列','环形阵列 · Z 轴'))
        self.array_kind.currentIndexChanged.connect(self.array_options_changed)
        layout.addWidget(self.array_kind)
        self.array_form = QFormLayout()
        self.counts, self.spacing = [], []
        for i, axis in enumerate('XYZ'):
            count = NumberField(2 if i==0 else 1,1,100,'份',0)
            distance = NumberField(5,-10000,10000,'mm')
            self.array_form.addRow(f'{axis} 数量',count)
            self.array_form.addRow(f'{axis} 间距',distance)
            self.counts.append(count)
            self.spacing.append(distance)
        self.number = NumberField(6,1,100,'份',0)
        self.radius = NumberField(50,.1,10000,'mm')
        self.array_form.addRow('环形数量',self.number)
        self.array_form.addRow('中心半径',self.radius)
        layout.addLayout(self.array_form)
        self.spacing_mode = QComboBox()
        self.spacing_mode.addItems(('间距表示副本之间的净空','间距表示中心步距（可为负）'))
        layout.addWidget(self.spacing_mode)
        self.fuse = QCheckBox('融合重叠副本，去除内部面')
        self.fuse.setChecked(True)
        layout.addWidget(self.fuse)
        self.array_button = self.button(layout,'预览选中对象的阵列',self.run_array,True)
        for c in (*self.counts,*self.spacing,self.number,self.radius):
            c.valueChanged.connect(self.array_options_changed)
        self.spacing_mode.currentIndexChanged.connect(self.array_options_changed)
        self.fuse.toggled.connect(self.array_options_changed)
        self.array_notice = QLabel('预览后再“应用到 A”；源文件不会被修改')
        self.array_notice.setWordWrap(True)
        self.array_notice.setProperty('textRole','secondary')
        layout.addWidget(self.array_notice)
        layout.addStretch()
        self.inspector.addTab(array_page,'阵列')
        self.result_info = QLabel('尚未计算加工结果')
        self.result_info.setWordWrap(True)
        self.result_info.setProperty('textRole','secondary')
        outer.addWidget(self.result_info)
        row = QHBoxLayout()
        self.use_button = self.button(row,'应用结果到 A',self.result_to_a,True)
        self.save_result_button = self.button(row,'导出结果 STL',lambda:self.save_mesh(True))
        outer.addLayout(row)
        row = QHBoxLayout()
        self.undo_button = self.button(row,'撤销',self.undo)
        self.redo_button = self.button(row,'重做',self.redo)
        self.button(row,'导出选中',lambda:self.save_mesh(False))
        outer.addLayout(row)
        self.slice_button = self.button(outer,'送入模型与切片',self.send_to_slicer)
        self.tabs.insertTab(0,self.edit_panel,'模型编辑')
        self.tabs.setMinimumWidth(396)
        self.update_array_fields()
        self.change_mode()

    def document_state(self):
        return (self.sources.copy(), self.names.copy(), deepcopy(self.states), self.result, self.result_title,self.result_target)

    def snapshot(self):
        if self._restoring:
            return
        self.history.append(self.document_state())
        self.history = self.history[-40:]
        self.redo_stack.clear()
        self.dirty = True

    def restore_state(self, state):
        self.revision += 1
        self.sources, self.names, self.states, self.result, self.result_title,self.result_target = state
        self.dirty = True
        self.auto_timer.stop()
        if self.result is None:
            self.result_info.setText('已恢复输入 · 可重新计算加工结果')
        self.refresh_editor()
        self.frame_editor()

    def undo(self):
        if self.history and self.edit_future is None:
            self.redo_stack.append(self.document_state())
            self.restore_state(self.history.pop())

    def redo(self):
        if self.redo_stack and self.edit_future is None:
            self.history.append(self.document_state())
            self.restore_state(self.redo_stack.pop())

    def object_selected(self, row):
        if row in (0,1):
            self.view_mode.setCurrentIndex(1)
            self.active.setCurrentIndex(row)
            self.select_slot()
        elif row==2:
            self.view_mode.setCurrentIndex(2)
        self.update_visibility()

    def current_world(self, key):
        mesh = self.sources[key]
        return geometry.transformed(mesh, **self.states[key]) if mesh is not None else None

    def select_slot(self):
        key = self.selected()
        with QSignalBlocker(self.object_list):
            self.object_list.setCurrentRow(0 if key=='A' else 1)
        mesh = self.current_world(key)
        anchor = np.r_[mesh.bounds.mean(axis=0)[:2],mesh.bounds[0,2]] if mesh is not None else [0,0,0]
        for kind, controls in self.fields.items():
            values = anchor if kind=='translation' else self.states[key][kind]
            for control, value in zip(controls,values):
                with QSignalBlocker(control):
                    control.setValue(value)
                control.setEnabled(mesh is not None)
        extents = (self.sources[key].extents*np.array(self.states[key]['scale'])
                   if mesh is not None else [0,0,0])
        for control,value in zip(self.dimension_fields,extents):
            with QSignalBlocker(control):
                control.setValue(value)
            control.setEnabled(mesh is not None)
        self.source_info.setText((f'{key} · 世界尺寸 ' + ' × '.join(f'{v:.2f}' for v in mesh.extents) + ' mm')
                                 if mesh is not None else f'{key} 尚未载入 · STL 坐标保留，单位按毫米解释')
        self.update_result_buttons()
        self.update_visibility()

    def change_mode(self):
        mode = self.transform_mode.currentIndex()
        self.transform_stack.setCurrentIndex(mode)
        self.scale_link.setVisible(mode>=2)
        self.transform_hint.setText(('XY 为包围盒中心，Z 为底面高度', '绕自身包围盒中心，依次 X → Y → Z',
            '1 × 表示原尺寸；开启比例锁定可整体放大缩小', '输入旋转前的局部尺寸；上方另显示旋转后的世界尺寸')[mode])
        self.update_steps()

    def update_steps(self):
        step = self.step_choice.currentData()
        for controls in (*self.fields.values(),self.dimension_fields):
            for control in controls:
                control.setSingleStep(step)

    def transform_changed(self,kind,axis,value):
        key = self.selected()
        source = self.sources[key]
        if source is None:
            return
        self.snapshot()
        state = self.states[key]
        if kind in ('scale','dimension'):
            old = np.array(state['scale'])
            if kind=='dimension' and source.extents[axis]<=1e-10:
                self.result_info.setText('该方向原始尺寸为零，不能按尺寸缩放')
                self.select_slot()
                return
            target = value/source.extents[axis] if kind=='dimension' else value
            changed = old*target/old[axis] if self.scale_link.isChecked() else old.copy()
            changed[axis] = target
            if np.any(changed<.001) or np.any(changed>1000):
                self.result_info.setText('倍率需在 0.001 到 1000 之间，请减少目标尺寸')
                self.select_slot()
                return
            state['scale'] = changed.tolist()
        elif kind=='translation':
            mesh = self.current_world(key)
            current = mesh.bounds.mean(axis=0)[axis] if axis<2 else mesh.bounds[0,2]
            state['translation'][axis] += value-current
        else:
            state[kind][axis] = value
        self.invalidate_result()
        self.refresh_editor()

    def invalidate_result(self,*_):
        self.revision += 1
        self.result, self.result_title = None, ''
        self.dirty = True
        self.result_info.setText('输入已修改 · 重新计算以更新加工结果')
        self.update_result_buttons()
        self.update_visibility()
        self.queue_preview()

    def reset_transform(self):
        self.snapshot()
        self.states[self.selected()] = fresh_state()
        self.invalidate_result()
        self.refresh_editor()

    def center_on_bed(self):
        key = self.selected()
        mesh = self.current_world(key)
        if mesh is None:
            return
        self.snapshot()
        delta = -mesh.bounds.mean(axis=0)
        delta[2] = -mesh.bounds[0,2]
        self.states[key]['translation'] = (np.array(self.states[key]['translation'])+delta).tolist()
        self.invalidate_result()
        self.refresh_editor()
        self.frame_editor()

    def align_b(self,bottom):
        a,b = self.current_world('A'),self.current_world('B')
        if a is None or b is None:
            self.result_info.setText('请先载入 A 和 B')
            return
        self.snapshot()
        delta = a.bounds.mean(axis=0)-b.bounds.mean(axis=0)
        if bottom:
            delta[2] = a.bounds[0,2]-b.bounds[0,2]
        self.states['B']['translation'] = (np.array(self.states['B']['translation'])+delta).tolist()
        self.invalidate_result()
        self.refresh_editor()

    def remove_selected(self):
        self.snapshot()
        key = self.selected()
        self.sources[key],self.names[key],self.states[key] = None,'未载入',fresh_state()
        self.invalidate_result()
        self.refresh_editor()

    def refresh_editor(self):
        for key in ('A','B'):
            mesh = self.current_world(key)
            self.world[key] = mesh
            self.edit_actors[key].GetMapper().SetInputData(geometry.to_vtk(mesh) if mesh is not None else None)
            index = 0 if key=='A' else 1
            tag = '' if mesh is None else (' · 实体' if mesh.is_volume else ' · 非封闭/方向异常')
            self.object_list.item(index).setText(f'{key} · {self.names[key]}{tag}')
        if self.result is not None:
            self.edit_actors['result'].GetMapper().SetInputData(geometry.to_vtk(self.result))
            self.result_info.setText((self.result_title+'\n' if self.result_title else '') + geometry.describe(self.result))
        self.object_list.item(2).setText('结果 · '+ ('可应用 / 导出' if self.undo_result_mesh() is not None else '尚未计算'))
        self.export_action.setEnabled(any(m is not None for m in self.sources.values()) or self.result is not None)
        self.reset_action.setEnabled(True)
        self.select_slot()
        self.update_result_buttons()
        self.update_visibility()
        if self.tabs.currentWidget() is self.edit_panel:
            self.statusBar().showMessage('模型加工 · 左键旋转 / 滚轮缩放 / F 聚焦 · 原文件保持不变')

    def update_result_buttons(self):
        busy = self.edit_future is not None
        ready = self.undo_result_mesh() is not None
        for button in (self.use_button,self.save_result_button,self.slice_button):
            button.setEnabled(ready and not busy)
        self.slice_button.setEnabled(not busy and (ready or self.sources[self.selected()] is not None))
        self.use_button.setText(f'阵列写入 {self.result_target}' if self.result_title.startswith('阵列') else '应用结果到 A')
        self.undo_button.setEnabled(bool(self.history) and not busy)
        self.redo_button.setEnabled(bool(self.redo_stack) and not busy)
        self.boolean_button.setEnabled(not busy and all(m is not None for m in self.sources.values()))
        self.array_button.setEnabled(not busy and self.sources[self.selected()] is not None)

    def queue_preview(self,*_):
        if hasattr(self,'auto_preview') and self.auto_preview.isChecked():
            self.auto_timer.start()
        else:
            self.auto_timer.stop()

    def auto_compute(self):
        if (self.auto_preview.isChecked() and self.edit_future is None and
                all(m is not None for m in self.sources.values())):
            self.run_boolean()

    def run_boolean(self):
        self.auto_timer.stop()
        self.view_mode.setCurrentIndex(0)
        self.job_target = 'A'
        self.job_kind = self.operation.currentText()
        super().run_boolean()

    def run_array(self):
        self.auto_preview.setChecked(False)
        self.auto_timer.stop()
        self.view_mode.setCurrentIndex(0)
        self.refresh_editor()
        mesh = self.world[self.selected()]
        if mesh is None:
            return
        counts = tuple(int(c.value()) for c in self.counts)
        spacing = np.array([c.value() for c in self.spacing])
        if self.spacing_mode.currentIndex()==0:
            if (spacing<0).any():
                self.result_info.setText('净空不能为负；需要重叠副本请切换到中心步距')
                return
            spacing += mesh.extents
        total = int(self.number.value()) if self.array_kind.currentIndex() else int(np.prod(counts))
        self.job_kind = f'阵列预览 · {total} 份' + (' · 已融合' if self.fuse.isChecked() else ' · 仅拼接网格')
        self.job_target = self.selected()
        self.start_job(geometry.array_mesh,mesh,kind='circle' if self.array_kind.currentIndex() else 'grid',
            counts=counts,spacing=tuple(spacing),number=int(self.number.value()),
            radius=self.radius.value(),fuse=self.fuse.isChecked())

    def finish_job(self):
        if self.edit_future is None or not self.edit_future.done():
            return
        self.edit_timer.stop()
        future,self.edit_future = self.edit_future,None
        try:
            result = future.result()
            if self.job_revision!=self.revision:
                self.result_info.setText('输入已变化，丢弃过期结果')
                self.queue_preview()
            else:
                self.result,self.result_title = result,self.job_kind
                self.result_target = self.job_target
                self.dirty = True
                self.edit_actors['result'].GetMapper().SetInputData(geometry.to_vtk(result))
                self.result_info.setText(self.result_title+'\n'+geometry.describe(result))
                self.object_list.item(2).setText('结果 · 可应用 / 导出' if len(result.faces) else '结果 · 空集')
        except Exception as error:
            self.result_info.setText(f'无法完成：{error}')
            self.auto_timer.stop()
        self.update_result_buttons()
        self.update_visibility()

    def result_to_a(self):
        mesh = self.undo_result_mesh()
        if mesh is None:
            return
        if self.result_title.startswith('阵列'):
            target = self.result_target
            self.set_source(target,mesh,f'阵列后的{target}')
            self.auto_preview.setChecked(False)
            self.result_info.setText(f'阵列已写入 {target}，另一输入保留；可继续做布尔运算')
            return
        # Application ends the tool operation so a retained B cannot be cut twice.
        self.snapshot()
        self.sources = {'A':mesh,'B':None}
        self.names = {'A':self.result_title or '加工后的模型','B':'未载入'}
        self.states = {'A':fresh_state(),'B':fresh_state()}
        self.auto_preview.setChecked(False)
        self.invalidate_result()
        self.result_info.setText('已应用到 A；工具 B 已移除，可撤销恢复全部输入')
        self.active.setCurrentIndex(0)
        self.refresh_editor()

    def send_to_slicer(self):
        mesh = self.undo_result_mesh()
        title = '加工结果'
        if mesh is None:
            mesh = self.current_world(self.selected())
            title = self.names[self.selected()]
        if mesh is not None:
            self.display_mesh(geometry.to_vtk(mesh),HERE/'未保存的加工结果.stl',y_up=False)
            self._ui_slice_revision = self.revision
            self.statusBar().showMessage(f'{title} 已送入切片 · 保持尺寸、整体居中落地')

    def array_options_changed(self,*_):
        if not hasattr(self,'fuse'):
            return
        self.update_array_fields()
        self.dirty = True
        if self.result_title.startswith('阵列'):
            self.invalidate_result()
            self.auto_timer.stop()

    def update_primitive(self):
        kind = self.primitive.currentIndex()
        for control,show in ((self.tool_diameter,kind!=1),(self.tool_height,kind!=2),
                              (self.tool_width,kind==1),(self.tool_depth,kind==1)):
            self.tool_form.setRowVisible(control,show)

    def create_tool(self):
        kind = self.primitive.currentIndex()
        if kind==0:
            mesh = trimesh.creation.cylinder(radius=self.tool_diameter.value()/2,
                height=self.tool_height.value(),sections=96)
        elif kind==1:
            mesh = trimesh.creation.box(extents=(self.tool_width.value(),self.tool_depth.value(),self.tool_height.value()))
        else:
            mesh = trimesh.creation.icosphere(subdivisions=3,radius=self.tool_diameter.value()/2)
        a = self.current_world('A')
        if a is not None:
            mesh.apply_translation(a.bounds.mean(axis=0))
        else:
            mesh.apply_translation((0,0,mesh.extents[2]/2))
        self.set_source('B',mesh,self.primitive.currentText().split(' · ')[0]+'切刀')
        self.operation.setCurrentIndex(1)
        self.view_mode.setCurrentIndex(1)
        self.inspector.setCurrentIndex(0)

    def mount_demo(self):
        plate = trimesh.creation.box(extents=(60,40,8))
        plate.apply_translation((0,0,4))
        self.set_source('A',plate,'安装板 · 60 × 40 × 8 mm')
        self.tool_diameter.setValue(10)
        self.tool_height.setValue(30)
        self.primitive.setCurrentIndex(0)
        self.create_tool()
        self.auto_preview.setChecked(True)
        self.inspector.setCurrentIndex(1)
        self.view_mode.setCurrentIndex(0)
        self.run_boolean()

    def update_visibility(self,*_):
        # B is a wire tool, never a second coplanar filled surface.
        super().update_visibility()
        if not hasattr(self,'edit_panel') or not hasattr(self,'view_mode'):
            return
        editing = self.tabs.currentWidget() is self.edit_panel
        mode = self.view_mode.currentIndex()
        ready = self.undo_result_mesh() is not None
        show_result = editing and ready and mode in (0,2)
        for key in ('A','B'):
            actor = self.edit_actors[key]
            visible = editing and self.sources[key] is not None and (
                mode==1 or mode==3 and self.selected()==key or
                mode==0 and (not ready or self.operands.isChecked()) or
                mode==2 and self.operands.isChecked())
            actor.SetVisibility(visible)
            prop = actor.GetProperty()
            prop.SetOpacity(1)
            if (key=='B' and mode!=3) or show_result:
                prop.SetRepresentationToWireframe()
                prop.SetLineWidth(1.3)
                mapper = actor.GetMapper()
                mapper.SetResolveCoincidentTopologyToPolygonOffset()
                mapper.SetRelativeCoincidentTopologyLineOffsetParameters(-1,-1)
                if hasattr(self,'tool_silhouettes') and self.world[key] is not None:
                    silhouette = self.tool_silhouettes[key]
                    silhouette.SetInputData(geometry.to_vtk(self.world[key]))
                    mapper.SetInputConnection(silhouette.GetOutputPort())
            else:
                prop.SetRepresentationToSurface()
                if self.world[key] is not None:
                    actor.GetMapper().SetInputData(geometry.to_vtk(self.world[key]))
        self.edit_actors['result'].SetVisibility(show_result)
        if hasattr(self,'selection_actor'):
            selected_mesh = self.world[self.selected()]
            show = editing and selected_mesh is not None and mode!=2 and not show_result
            self.selection_actor.SetVisibility(show)
            if show:
                self.selection_filter.SetInputData(geometry.to_vtk(selected_mesh))
        if editing:
            self.preview_action.setText('送入切片')
            self.preview_action.setEnabled(ready or self.sources[self.selected()] is not None)
        self.color_mode.setEnabled(not editing)
        self.color_action.setEnabled(not editing and self.color_mode.currentText()=='单色')
        if hasattr(self, 'viewport_style'):
            self.viewport_style.apply()
        self.viewport.update()

    def toggle_preview(self):
        if hasattr(self,'edit_panel') and self.tabs.currentWidget() is self.edit_panel:
            self.send_to_slicer()
        else:
            super().toggle_preview()

    def pick_object(self,interactor,*_):
        if self.tabs.currentWidget() is not self.edit_panel:
            return
        picker = vtk.vtkPropPicker()
        picker.PickFromListOn()
        for actor in self.edit_actors.values():
            picker.AddPickList(actor)
        x,y = interactor.GetEventPosition()
        picker.Pick(x,y,0,self.renderer)
        actor = picker.GetActor()
        for key in ('A','B'):
            if actor is self.edit_actors[key]:
                self.active.setCurrentIndex(0 if key=='A' else 1)
                self.select_slot()

    def options(self):
        return dict(operation=self.operation.currentIndex(),array_kind=self.array_kind.currentIndex(),
            counts=[int(c.value()) for c in self.counts],spacing=[c.value() for c in self.spacing],
            number=int(self.number.value()),radius=self.radius.value(),fuse=self.fuse.isChecked(),
            spacing_mode=self.spacing_mode.currentIndex(),result_title=self.result_title,result_target=self.result_target)

    def save_project(self,save_as=False):
        path = self.project_path
        if save_as or path is None:
            name,_ = QFileDialog.getSaveFileName(self,'保存加工工程',str(path or HERE/'模型加工.meshwork'),
                                                '加工工程 (*.meshwork)')
            if not name:
                return False
            path = Path(name)
            if not path.suffix:
                path = path.with_suffix('.meshwork')
            if path.suffix.lower()!='.meshwork':
                QMessageBox.warning(self,'文件类型不匹配','加工工程请使用 .meshwork 扩展名；STL 请使用导出按钮。')
                return False
        try:
            geometry.save_project(path,self.sources,self.names,self.states,self.result,self.options())
        except Exception as error:
            QMessageBox.warning(self,'保存失败',str(error))
            return False
        self.project_path,self.dirty = path,False
        self.statusBar().showMessage(f'工程已保存 · {path.name} · 包含原网格和变换参数')
        return True

    def confirm_discard(self):
        if not self.dirty or getattr(self,'_skip_discard_prompt',False):
            return True
        answer = QMessageBox.question(self,'未保存的加工工程','保存当前工程后继续？',
            QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
        if answer==QMessageBox.StandardButton.Save:
            return self.save_project()
        return answer==QMessageBox.StandardButton.Discard

    def open_project(self):
        name,_ = QFileDialog.getOpenFileName(self,'打开加工工程',str(HERE),'加工工程 (*.meshwork)')
        if name and self.confirm_discard():
            self.load_project(Path(name))

    def open_test_model(self,path):
        if self.confirm_discard():
            self.load_project(path)

    def load_project(self,path):
        try:
            meshes,meta = geometry.read_project(path)
        except Exception as error:
            QMessageBox.warning(self,'工程读取失败',str(error))
            return
        self.revision += 1
        self.sources = {key:meshes[key] for key in ('A','B')}
        self.names,self.states,self.result = meta['names'],meta['states'],meshes['result']
        options = meta.get('options',{})
        widgets = (self.operation,self.array_kind,self.spacing_mode,self.fuse,*self.counts,
                   *self.spacing,self.number,self.radius,self.auto_preview)
        blockers = [QSignalBlocker(w) for w in widgets]
        self.operation.setCurrentIndex(options.get('operation',1))
        self.array_kind.setCurrentIndex(options.get('array_kind',0))
        self.spacing_mode.setCurrentIndex(options.get('spacing_mode',0))
        self.fuse.setChecked(options.get('fuse',True))
        for field,value in zip(self.counts,options.get('counts',[2,1,1])):
            field.setValue(value)
        for field,value in zip(self.spacing,options.get('spacing',[5,5,5])):
            field.setValue(value)
        self.number.setValue(options.get('number',6))
        self.radius.setValue(options.get('radius',50))
        self.auto_preview.setChecked(False)
        del blockers
        self.auto_timer.stop()
        self.result_title = options.get('result_title','已保存结果')
        self.result_target = options.get('result_target','A')
        self.history.clear()
        self.redo_stack.clear()
        self.project_path,self.dirty = Path(path),False
        self.result_info.setText('工程已载入 · 尚未计算结果')
        self.update_array_fields()
        self.refresh_editor()
        self.tabs.setCurrentWidget(self.edit_panel)
        self.frame_editor()

    def new_project(self):
        if self.confirm_discard():
            self.snapshot()
            self.sources = {'A':None,'B':None}
            self.names = {'A':'未载入','B':'未载入'}
            self.states = {'A':fresh_state(),'B':fresh_state()}
            self.auto_preview.setChecked(False)
            self.invalidate_result()
            self.history.clear()
            self.redo_stack.clear()
            self.project_path,self.dirty = None,False
            self.refresh_editor()

    def closeEvent(self,event):
        if self.isVisible() and not self.confirm_discard():
            event.ignore()
            return
        self.auto_timer.stop()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    window = ModelEditor()
    window.show()
    window.viewport.Initialize()
    return app.exec()


if __name__=='__main__':
    sys.exit(main())
