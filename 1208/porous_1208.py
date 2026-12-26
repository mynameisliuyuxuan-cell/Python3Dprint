"""Bridge between the workbench and the two standalone implicit-model labs."""
import sys
from pathlib import Path
from unified_workspace_1208 import UnifiedWorkspace

import trimesh
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (QToolBar, QToolButton, QPushButton, QComboBox, QLabel,
                             QMessageBox, QWidget, QSizePolicy)
import mesh_tools_1208 as geometry

HERE = Path(__file__).resolve().parent
ROLES = ['主体 A', '工具 B', '加工结果']


def install(w):
    bar = next(t for t in w.findChildren(QToolBar) if t.windowTitle() == '工作流程')
    button = QToolButton(bar)
    button.setText('多孔结构')
    button.setObjectName('workflowTask')
    menu = w.menuBar().addMenu('多孔结构')
    button.setMenu(menu)
    button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    before = next((a for a in bar.actions() if '切片' in a.text() or
                   '切片' in getattr(bar.widgetForAction(a), 'text', lambda: '')()), None)
    bar.insertWidget(before, button)
    w.workspace = UnifiedWorkspace(w, lambda graded: launch(w, graded))
    w.open_porous = lambda graded: w.workspace.activate(2 if graded else 1)
    for flag, label in enumerate(['周期结构与镂空设计', '梯度设计与双结构过渡']):
        menu.addAction(label, lambda checked=False, g=flag: w.open_porous(g))


def launch(owner, graded):
    for folder in ('1215', '1222'):
        path = str(HERE.parent / folder)
        if path not in sys.path:
            sys.path.insert(0, path)
    try:
        if graded:
            from gradient_lab import Studio as Base
        else:
            from tpms_lab import Lab as Base
    except ImportError as error:
        QMessageBox.warning(owner, '多孔结构组件缺失', str(error))
        return

    lab = Base(owner.workspace.stack, initial=not getattr(owner, "receiving_recipe", False))
    title = '梯度设计' if graded else '周期结构'
    lab.setWindowTitle('层构 LayerLab  /  ' + title)
    lab.setWindowIcon(owner.windowIcon())
    lab.setStyleSheet((HERE/'porous.qss').read_text(encoding='utf8'))
    bar = lab.addToolBar('工作台交互')
    bar.setMovable(False)
    def add(widget, name=''):
        if name:
            widget.setObjectName(name)
        bar.addWidget(widget)
        return widget
    add(QLabel('LayerLab   /   ' + title), 'brand')
    source = add(QComboBox())
    source.addItems(ROLES)
    source.setCurrentIndex(0 if owner.selected() == 'A' else 1)
    take = add(QPushButton('读取外形'))
    take.setToolTip('读取已变换的外形，重置局部标记并重新生成')
    space = add(QWidget())
    space.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    lab.hint = add(QLabel(), 'hint')
    target = add(QComboBox())
    target.addItems(['主体 A', '工具 B', '切片设置'])
    target.setCurrentIndex(1 if owner.sources['A'] is not None else 0)
    send = add(QPushButton('送回工作台'), 'send')
    send.setToolTip('传递完整实体，剖切显示仅用于观察。对照模式取最右侧结果或所选结构。')
    if graded:
        lab.readout.setWordWrap(True)
        lab.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lab.status.setMinimumHeight(94)

    def incoming():
        i = source.currentIndex()
        return owner.undo_result_mesh() if i == 2 else owner.current_world('AB'[i])

    def read():
        if lab.job is not None:
            return
        try:
            mesh = incoming()
            if mesh is None or not mesh.is_volume:
                QMessageBox.information(lab, '无法读取外形', '请先在工作台准备对应的封闭实体。')
                return
            from fields import WorkspaceMesh
            path = WorkspaceMesh(source.currentText(), mesh)
            lab.input_is_result = source.currentIndex() == 2
            lab.input_revision = revision_token()
            if graded:
                lab.file = path
                lab.openfile.setText(path.name)
                lab.shape.setCurrentIndex(3)
                lab.clear(reset=True)
                lab.compare.setCurrentIndex(0)
                lab.run()
            else:
                if isinstance(lab.path, WorkspaceMesh): lab.lengths.pop(lab.path, None)
                lab.path = path
                lab.lengths[path] = float(max(mesh.extents))
                lab.shape.setCurrentIndex(2)
                lab.mode.setCurrentIndex(1)
                lab.open.setText(path.name)
                lab.dirty()
                lab.generate()
        except Exception as e:
            QMessageBox.warning(lab, '读取失败', str(e))

    def result():
        if lab.job is not None or not getattr(lab, 'valid', False) or not lab.rows:
            return None
        return lab.rows[-1] if graded else lab.rows[lab.pick.currentIndex()][1]

    def current_input():
        if graded:
            return lab.file if lab.shape.currentIndex()==3 else None
        return lab.path if lab.shape.currentIndex()==2 else None

    def revision_token():
        return (owner.revision, owner._result_epoch if lab.input_is_result else None)

    def is_stale():
        from fields import WorkspaceMesh
        return isinstance(current_input(), WorkspaceMesh) and lab.input_revision != revision_token()

    def sync():
        m = result()
        stale = is_stale()
        busy = lab.job is not None
        take.setEnabled(not busy and owner.edit_future is None)
        send.setEnabled(not stale and m is not None and m.is_volume and owner.edit_future is None
                        and owner.future is None and owner.relief_future is None)
        lab.hint.setText('输入已变化：重新读取外形' if stale else '计算中…' if busy else '请重新生成' if m is None else
                         '仅供观察 · 非封闭实体' if not m.is_volume else
                         f'封闭实体  ·  {len(m.faces):,} 面')

    def transfer():
        m = result()
        if m is None or not m.is_volume or is_stale():
            return
        if any(task is not None for task in (owner.edit_future, owner.future, owner.relief_future)):
            return
        i = target.currentIndex()
        try:
            mesh = trimesh.Trimesh(m.vertices.copy(), m.faces.copy(), process=False)
            from fields import WorkspaceMesh
            inp = current_input()
            if graded and isinstance(inp, WorkspaceMesh):
                # Graded solver uses box-centered coordinates; restore the source world frame.
                mesh.apply_translation(inp.center)
            if not mesh.is_volume:
                raise ValueError('实体检查失败，请调整采样或壁厚后重新生成。')
            # Never render to an invisible/detached QVTK native window.
            if i == 2:
                owner.workspace.activate(0)
                owner.render_window.MakeCurrent()
                owner.display_mesh(geometry.to_vtk(mesh), HERE/(title+'.stl'), y_up=False)
                owner.tabs.setCurrentWidget(owner.settings_panel)
            else:
                key = 'AB'[i]
                if owner.sources[key] is not None and QMessageBox.question(
                        lab, '替换对象', f'替换{ROLES[i]}并清除旧加工预览？可撤销。',
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
                owner.workspace.activate(0)
                owner.render_window.MakeCurrent()
                owner.set_source(key, mesh, title)
        except Exception as e:
            QMessageBox.warning(lab, '传递失败', str(e))

    take.clicked.connect(read)
    send.clicked.connect(transfer)
    lab.bridge = source, take, target, send
    lab.sync_timer = QTimer(lab)
    lab.sync_timer.timeout.connect(sync)
    lab.sync_timer.start(200)
    sync()
    from workspace_chrome_1208 import decorate_porous_bridge
    decorate_porous_bridge(lab,bar,source,take,target,send,graded)
    return lab
