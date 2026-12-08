"""December 8: mesh Boolean operations, transforms and arrays in the viewer."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "1117"))
from PyQt6.QtCore import QSignalBlocker, QTimer
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)
import trimesh
import vtk
from image_relief_viewer import ImageReliefViewer
import mesh_tools_1208 as geometry


def fresh_state():
    return dict(scale=[1., 1., 1.], rotation=[0., 0., 0.], translation=[0., 0., 0.])


class ModelEditor(ImageReliefViewer):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("3D 打印查看器 · 布尔与阵列实验")
        self.resize(1280, 860)
        self.sources = {"A": None, "B": None}
        self.names = {"A": "未载入", "B": "未载入"}
        self.states = {"A": fresh_state(), "B": fresh_state()}
        self.world = {"A": None, "B": None}
        self.result = None
        self.revision = 0
        self.undo_state = None
        self.edit_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="MeshOperation")
        self.edit_future = None
        self.edit_timer = QTimer(self)
        self.edit_timer.setInterval(80)
        self.edit_timer.timeout.connect(self.finish_job)
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(150)
        self.preview_timer.timeout.connect(self.refresh_editor)
        self.edit_actors = {}
        for key, color in (("A", (.92, .23, .23)), ("B", (.22, .57, .94)),
                           ("result", (.38, .80, .59))):
            mapper = vtk.vtkPolyDataMapper()
            actor = vtk.vtkActor()
            actor.SetMapper(mapper)
            actor.GetProperty().SetColor(*color)
            actor.VisibilityOff()
            self.renderer.AddActor(actor)
            self.edit_actors[key] = actor
        self.build_editor()
        self.tabs.currentChanged.connect(self.update_visibility)
        self.tabs.setCurrentWidget(self.edit_panel)
        self.update_visibility()

    def heading(self, layout, text):
        label = QLabel(text)
        label.setObjectName("sectionHeading")
        layout.addWidget(label)

    def button(self, layout, label, callback, primary=False):
        button = QPushButton(label)
        button.clicked.connect(callback)
        if primary:
            button.setObjectName("primary")
        layout.addWidget(button)
        return button

    def build_editor(self):
        self.edit_panel = QWidget()
        outer = QVBoxLayout(self.edit_panel)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("parameterScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        body.setObjectName("workspacePage")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(16, 8, 16, 16)
        layout.setSpacing(8)
        scroll.setWidget(body)
        outer.addWidget(scroll)
        self.heading(layout, "输入模型 · A 红 / B 蓝 / 结果绿")
        row = QHBoxLayout()
        self.button(row, "载入 A", lambda: self.import_slot("A"))
        self.button(row, "载入 B", lambda: self.import_slot("B"))
        layout.addLayout(row)
        self.source_info = QLabel()
        self.source_info.setWordWrap(True)
        self.source_info.setProperty("textRole", "secondary")
        layout.addWidget(self.source_info)
        row = QHBoxLayout()
        self.button(row, "相交方块示例", self.demo)
        self.button(row, "适应视图", self.frame_editor)
        layout.addLayout(row)
        self.active = QComboBox()
        self.active.addItems(("编辑 A", "编辑 B"))
        self.active.currentIndexChanged.connect(self.select_slot)
        layout.addWidget(self.active)
        self.heading(layout, "变换 · 绕自身包围盒中心，依次 X → Y → Z")
        form = QFormLayout()
        form.setVerticalSpacing(6)
        form.setHorizontalSpacing(12)
        self.fields = {}
        for kind, label, limits, value, suffix in (
            ("scale", "缩放", (.01, 100), 1, " ×"),
            ("rotation", "旋转", (-360, 360), 0, "°"),
            ("translation", "位置偏移", (-10000, 10000), 0, " mm"),
        ):
            controls = []
            row = QHBoxLayout()
            row.setSpacing(4)
            for axis in "XYZ":
                control = QDoubleSpinBox()
                control.setRange(*limits)
                control.setDecimals(2)
                control.setValue(value)
                control.setSuffix(suffix)
                control.setPrefix(f"{axis} ")
                control.setToolTip(f"{label} {axis}；绕自身中心缩放旋转，最后沿世界坐标平移")
                control.setMinimumWidth(0)
                control.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                control.setStyleSheet(
                    "QDoubleSpinBox { padding-right: 14px; }"
                    "QDoubleSpinBox::up-button { subcontrol-position: top right; width: 12px; }"
                    "QDoubleSpinBox::down-button { subcontrol-position: bottom right; width: 12px; }"
                )
                control.setSingleStep(.1 if kind == "scale" else 1)
                control.setKeyboardTracking(False)
                control.valueChanged.connect(self.change_transform)
                row.addWidget(control, 1)
                controls.append(control)
            form.addRow(label, row)
            self.fields[kind] = controls
        layout.addLayout(form)
        row = QHBoxLayout()
        self.button(row, "重置变换", self.reset_transform)
        self.button(row, "居中落地", self.center_on_bed)
        layout.addLayout(row)
        self.heading(layout, "布尔运算 · 使用变换后的 A 与 B")
        self.operation = QComboBox()
        for label, value in (("并集 A ∪ B", "union"), ("差集 A − B", "difference"),
                              ("差集 B − A", "reverse"), ("交集 A ∩ B", "intersection")):
            self.operation.addItem(label, value)
        layout.addWidget(self.operation)
        self.operation.currentIndexChanged.connect(self.invalidate_result)
        self.boolean_button = self.button(layout, "计算布尔结果", self.run_boolean, True)
        self.operands = QCheckBox("结果叠加半透明 A / B")
        self.operands.setChecked(True)
        self.operands.toggled.connect(self.update_visibility)
        layout.addWidget(self.operands)
        self.heading(layout, "阵列 · 使用当前选中的模型")
        self.array_kind = QComboBox()
        self.array_kind.addItems(("矩形阵列", "环形阵列（绕 Z 轴）"))
        layout.addWidget(self.array_kind)
        self.array_form = QFormLayout()
        self.counts, self.spacing = [], []
        for axis in "XYZ":
            count = QSpinBox()
            count.setRange(1, 100)
            count.setValue(2 if axis == "X" else 1)
            spacing = QDoubleSpinBox()
            spacing.setRange(-10000, 10000)
            spacing.setValue(40)
            spacing.setSuffix(" mm")
            self.array_form.addRow(f"{axis} 数量（含原件）", count)
            self.array_form.addRow(f"{axis} 中心间距", spacing)
            self.counts.append(count)
            self.spacing.append(spacing)
        self.number = QSpinBox()
        self.number.setRange(1, 100)
        self.number.setValue(8)
        self.radius = QDoubleSpinBox()
        self.radius.setRange(.01, 10000)
        self.radius.setValue(40)
        self.radius.setSuffix(" mm")
        self.array_form.addRow("环形数量", self.number)
        self.array_form.addRow("环形半径", self.radius)
        layout.addLayout(self.array_form)
        self.array_kind.currentIndexChanged.connect(self.update_array_fields)
        self.array_kind.currentIndexChanged.connect(self.invalidate_result)
        for control in (*self.counts, *self.spacing, self.number, self.radius):
            control.valueChanged.connect(self.invalidate_result)
        self.update_array_fields()
        self.fuse = QCheckBox("阵列副本做实体并集（去除重叠内部面）")
        self.fuse.setChecked(True)
        self.fuse.toggled.connect(self.invalidate_result)
        layout.addWidget(self.fuse)
        self.array_button = self.button(layout, "生成阵列结果", self.run_array)
        self.heading(layout, "结果与导出")
        self.result_info = QLabel("尚未计算结果")
        self.result_info.setWordWrap(True)
        self.result_info.setProperty("textRole", "secondary")
        layout.addWidget(self.result_info)
        self.use_button = self.button(layout, "结果替换 A（继续加工）", self.result_to_a)
        self.undo_button = self.button(layout, "撤销上一次替换 / 载入", self.undo)
        row = QHBoxLayout()
        self.button(row, "导出选中 STL", lambda: self.save_mesh(False))
        self.save_result_button = self.button(row, "导出结果 STL", lambda: self.save_mesh(True))
        layout.addLayout(row)
        self.slice_button = self.button(layout, "结果送入模型与切片", self.send_to_slicer)
        layout.addStretch()
        self.tabs.insertTab(0, self.edit_panel, "模型编辑")
        self.tabs.setMinimumWidth(396)
        self.refresh_editor()

    def selected(self):
        return "A" if self.active.currentIndex() == 0 else "B"

    def snapshot(self):
        self.undo_state = (self.sources.copy(), self.names.copy(), deepcopy(self.states))

    def undo(self):
        if self.undo_state is None:
            return
        self.sources, self.names, self.states = self.undo_state
        self.undo_state = None
        self.invalidate_result()
        self.select_slot()
        self.refresh_editor()
        self.frame_editor()

    def set_source(self, key, mesh, name):
        self.snapshot()
        self.sources[key], self.names[key], self.states[key] = mesh, name, fresh_state()
        self.invalidate_result()
        self.active.setCurrentIndex(0 if key == "A" else 1)
        self.select_slot()
        self.refresh_editor()
        self.tabs.setCurrentWidget(self.edit_panel)
        self.frame_editor()

    def import_slot(self, key):
        filename, _ = QFileDialog.getOpenFileName(self, f"载入模型 {key}", str(HERE),
                                                  "三维网格 (*.stl *.obj)")
        if filename:
            self.load_slot(key, Path(filename))

    def load_model(self, path):
        self.load_slot("A", Path(path))

    def load_slot(self, key, path):
        try:
            mesh = geometry.read_mesh(path)
        except Exception as error:
            QMessageBox.warning(self, "载入失败", str(error))
            return
        self.set_source(key, mesh, path.name)

    def demo(self):
        self.snapshot()
        a = trimesh.creation.box(extents=(30, 30, 30))
        b = trimesh.creation.box(extents=(30, 30, 30))
        a.apply_translation((0, 0, 15))
        b.apply_translation((15, 0, 15))
        self.sources = {"A": a, "B": b}
        self.names = {"A": "方块 A · 30 mm", "B": "方块 B · 错开 15 mm"}
        self.states = {"A": fresh_state(), "B": fresh_state()}
        self.invalidate_result()
        self.select_slot()
        self.refresh_editor()
        self.tabs.setCurrentWidget(self.edit_panel)
        self.frame_editor()

    def select_slot(self):
        for kind, controls in self.fields.items():
            for control, value in zip(controls, self.states[self.selected()][kind]):
                with QSignalBlocker(control):
                    control.setValue(value)
        self.update_result_buttons()

    def change_transform(self):
        self.states[self.selected()] = {
            kind: [control.value() for control in controls] for kind, controls in self.fields.items()
        }
        self.invalidate_result()
        self.preview_timer.start()

    def reset_transform(self):
        self.states[self.selected()] = fresh_state()
        self.select_slot()
        self.invalidate_result()
        self.refresh_editor()

    def center_on_bed(self):
        self.refresh_editor()
        key = self.selected()
        mesh = self.world[key]
        if mesh is None:
            return
        offset = -mesh.bounds.mean(axis=0)
        offset[2] = -mesh.bounds[0, 2]
        self.states[key]["translation"] = (self.states[key]["translation"] + offset).tolist()
        self.select_slot()
        self.invalidate_result()
        self.refresh_editor()
        self.frame_editor()

    def invalidate_result(self):
        self.revision += 1
        self.result = None
        self.result_info.setText("参数或模型已变化，请重新计算结果")
        self.update_result_buttons()
        self.update_visibility()
        if self.tabs.currentWidget() is self.edit_panel:
            self.statusBar().showMessage("模型编辑 · 左键旋转，滚轮缩放 · STL 无单位，本实验按毫米解释")

    def refresh_editor(self):
        info = []
        for key in ("A", "B"):
            source = self.sources[key]
            self.world[key] = geometry.transformed(source, **self.states[key]) if source is not None else None
            mesh = self.world[key]
            actor = self.edit_actors[key]
            actor.GetMapper().SetInputData(geometry.to_vtk(mesh) if mesh is not None else None)
            info.append(f"{key} · {self.names[key]}" + (f"\n{geometry.describe(mesh)}" if mesh is not None else ""))
        self.source_info.setText("\n".join(info))
        self.export_action.setEnabled(any(mesh is not None for mesh in self.sources.values()))
        self.reset_action.setEnabled(True)
        self.update_result_buttons()
        self.update_visibility()

    def update_array_fields(self):
        circle = self.array_kind.currentIndex() == 1
        for control in (*self.counts, *self.spacing):
            control.setEnabled(not circle)
            self.array_form.labelForField(control).setEnabled(not circle)
        for control in (self.number, self.radius):
            control.setEnabled(circle)
            self.array_form.labelForField(control).setEnabled(circle)

    def update_result_buttons(self):
        busy = self.edit_future is not None
        nonempty = self.result is not None and len(self.result.faces) > 0
        for button in (self.use_button, self.save_result_button, self.slice_button):
            button.setEnabled(nonempty and not busy)
        self.undo_button.setEnabled(self.undo_state is not None and not busy)
        self.boolean_button.setEnabled(not busy and all(mesh is not None for mesh in self.sources.values()))
        self.array_button.setEnabled(not busy and self.sources[self.selected()] is not None)

    def start_job(self, callback, *args, **kwargs):
        if self.edit_future is not None:
            return
        self.preview_timer.stop()
        self.job_revision = self.revision
        self.result = None
        self.edit_future = self.edit_pool.submit(callback, *args, **kwargs)
        self.result_info.setText("正在计算，可继续旋转观察；修改模型后本次结果会被丢弃")
        self.update_result_buttons()
        self.update_visibility()
        self.edit_timer.start()

    def run_boolean(self):
        self.refresh_editor()
        a, b = self.world["A"], self.world["B"]
        if a is None or b is None:
            return
        operation = self.operation.currentData()
        if operation == "reverse":
            a, b, operation = b, a, "difference"
        self.start_job(geometry.boolean, a, b, operation)

    def run_array(self):
        self.refresh_editor()
        mesh = self.world[self.selected()]
        if mesh is None:
            return
        self.start_job(geometry.array_mesh, mesh,
                       kind="circle" if self.array_kind.currentIndex() else "grid",
                       counts=tuple(c.value() for c in self.counts),
                       spacing=tuple(c.value() for c in self.spacing),
                       number=self.number.value(), radius=self.radius.value(), fuse=self.fuse.isChecked())

    def finish_job(self):
        if self.edit_future is None or not self.edit_future.done():
            return
        self.edit_timer.stop()
        future, self.edit_future = self.edit_future, None
        try:
            result = future.result()
            if self.job_revision != self.revision:
                self.result_info.setText("输入已变化，本次旧结果已丢弃，请重新计算")
            else:
                self.result = result
                self.edit_actors["result"].GetMapper().SetInputData(geometry.to_vtk(result))
                self.result_info.setText(geometry.describe(result))
                if not len(result.faces):
                    self.result_info.setText("结果为空：交集可能没有重叠，或差集被完全扣除。可调整位置后重试。")
        except Exception as error:
            self.result_info.setText(f"运算失败：{error}")
        self.update_result_buttons()
        self.update_visibility()

    def result_to_a(self):
        if self.result is not None and len(self.result.faces):
            self.set_source("A", self.result, "上一步运算结果")

    def undo_result_mesh(self):
        return self.result if self.result is not None and len(self.result.faces) else None

    def save_mesh(self, result):
        self.refresh_editor()
        mesh = self.undo_result_mesh() if result else self.world[self.selected()]
        if mesh is None:
            QMessageBox.information(self, "尚无模型", "请先载入选中模型或计算非空结果。")
            return
        directory = Path(self.experience.directory()) if getattr(self, "experience", None) else HERE
        dialog = QFileDialog(self, "导出 STL", str(directory / "加工结果.stl"), "STL (*.stl)")
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("stl")
        if dialog.exec():
            try:
                path = Path(dialog.selectedFiles()[0])
                if path.suffix.lower() != ".stl":
                    raise ValueError("请使用 .stl 扩展名。")
                geometry.export_stl(mesh, path)
            except Exception as error:
                QMessageBox.warning(self, "导出失败", str(error))
                return
            self.statusBar().showMessage(f"已导出 {path.name} · {geometry.describe(mesh)}")

    def export_stl(self):
        if hasattr(self, "edit_panel") and self.tabs.currentWidget() is self.edit_panel:
            self.save_mesh(self.undo_result_mesh() is not None)
        else:
            super().export_stl()

    def send_to_slicer(self):
        mesh = self.undo_result_mesh()
        if mesh is not None:
            self.display_mesh(geometry.to_vtk(mesh), HERE / "未保存的加工结果.stl", y_up=False)
            self.statusBar().showMessage("加工结果已送入模型与切片 · 保持尺寸，自动居中落地")

    def update_visibility(self, *_):
        super().update_visibility()
        if not hasattr(self, "edit_panel"):
            return
        editing = self.tabs.currentWidget() is self.edit_panel
        has_result = self.undo_result_mesh() is not None
        if editing:
            self.actor.VisibilityOff()
            self.height_legend.VisibilityOff()
            self.bed_grid.VisibilityOn()
            self.layer_rail.hide()
            self.timeline.hide()
            self.preview_action.setEnabled(False)
            self.preview_action.setText("请先将结果送入切片")
        for key in ("A", "B"):
            actor = self.edit_actors[key]
            actor.SetVisibility(editing and self.sources[key] is not None and
                                (not has_result or self.operands.isChecked()))
            actor.GetProperty().SetOpacity(.18 if has_result else 1)
        self.edit_actors["result"].SetVisibility(editing and has_result)
        self.viewport.update()

    def frame_editor(self):
        meshes = [mesh for mesh in self.world.values() if mesh is not None]
        if self.undo_result_mesh() is not None:
            meshes.append(self.result)
        if meshes:
            import numpy as np
            low = np.min([mesh.bounds[0] for mesh in meshes], axis=0)
            high = np.max([mesh.bounds[1] for mesh in meshes], axis=0)
            self.frame_view((low[0], high[0], low[1], high[1], low[2], high[2]))

    def reset_view(self):
        if hasattr(self, "edit_panel") and self.tabs.currentWidget() is self.edit_panel:
            self.frame_editor()
        else:
            super().reset_view()

    def closeEvent(self, event):
        self.edit_timer.stop()
        self.preview_timer.stop()
        self.edit_pool.shutdown(wait=False, cancel_futures=True)
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    window = ModelEditor()
    window.show()
    window.viewport.Initialize()
    window.demo()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
