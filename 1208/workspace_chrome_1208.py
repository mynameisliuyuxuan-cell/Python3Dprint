"""Presentation-only chrome shared by the integrated model and porous workspaces.

Keep the original actions, selectors and callbacks; a workspace switch changes
presentation, not the document or solver. This module must not run geometry.
"""
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QComboBox, QLabel, QSizePolicy, QToolBar, QWidget,
)

STYLE = Path(__file__).with_name('unified_workspace.qss')


def install_workspace_chrome(workspace, frame, layout):
    owner, nav = workspace.owner, workspace.nav
    # The navigation belongs to the window, not just the viewport (which can
    # become narrower when the editor's dock is visible).
    bar = QToolBar('工作区', owner)
    bar.setObjectName('workspaceNavigation')
    bar.setMovable(False)
    bar.setFloatable(False)
    bar.toggleViewAction().setVisible(False)
    workflow = next((t for t in workspace.tools if t.windowTitle() == '工作流程'), None)
    if workflow is not None:
        owner.insertToolBar(workflow, bar)
        owner.insertToolBarBreak(workflow)
        # The global tabs replace the duplicate toolbar entry; retain its
        # widget/action and menu for existing menu integrations.
        for action in workflow.actions():
            widget = workflow.widgetForAction(action)
            if widget is not None and getattr(widget, "text", lambda: "")() == "多孔结构":
                action.setVisible(False)
    else:
        owner.addToolBar(Qt.ToolBarArea.TopToolBarArea, bar)
    layout.removeWidget(nav)
    nav.setParent(bar)
    nav.setObjectName('workspaceTabs')
    nav.setDrawBase(False)
    nav.setUsesScrollButtons(True)
    nav.setElideMode(Qt.TextElideMode.ElideNone)
    nav.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    nav.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    bar.addWidget(nav)
    workspace.chrome_toolbar = bar
    workspace.chrome_shortcuts = []
    for i, name in enumerate(workspace.labels):
        shortcut = QShortcut(QKeySequence(f'Alt+{i + 1}'), nav)
        shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        shortcut.activated.connect(lambda index=i: workspace.activate(index))
        workspace.chrome_shortcuts.append(shortcut)
        nav.setTabToolTip(i, f'{name}（Alt+{i + 1}）')
        nav.setAccessibleTabName(i, name)
    owner.setStyleSheet(owner.styleSheet() + '\n' + STYLE.read_text(encoding='utf-8'))
    # QToolBar may otherwise reserve its inherited icon/handle height as well
    # as the 40px tab. Explicit logical sizes keep click targets and density
    # constant across normal and high-DPI displays.
    nav.setFixedHeight(42)
    bar.setFixedHeight(50)

    def status_for_page(index):
        # Never display source-editor warnings/step counters while another
        # page is active; its status strip owns relevant context.
        owner.statusBar().setVisible(index == 0)
    workspace.stack.currentChanged.connect(status_for_page)
    status_for_page(workspace.active)


def _label(text, parent):
    item = QLabel(text, parent)
    item.setObjectName('workspaceFieldLabel')
    return item


def decorate_porous_bridge(lab, bar, source, take, target, send, graded):
    """Make source, explicit read action, destination and return always legible."""
    bar.setObjectName('workspaceTransfer')
    bar.setWindowTitle('输入与输出')
    bar.setFloatable(False)
    bar.toggleViewAction().setVisible(False)
    # Reuse the original label and action widgets, without recreating or
    # reconnecting any button. The local page title is already in the top tabs.
    brand = bar.findChild(QLabel, 'brand')
    if brand is not None:
        brand.setText('来源')
        brand.setObjectName('workspaceFieldLabel')
    for select, name in ((source, '读取来源'), (target, '回传目标')):
        select.setAccessibleName(name)
        select.setMinimumContentsLength(8)
        select.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        select.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    source.setToolTip('选择已在工作台中的对象；点击“读取外形”才会更新当前结构。')
    target.setToolTip('将有效的完整实体替换至指定对象，或直接传至切片设置。')
    take.setAccessibleName('从工作台读取选定外形')
    send.setAccessibleName('将生成的封闭实体送回工作台')
    for action in bar.actions():
        widget = bar.widgetForAction(action)
        if widget is lab.hint:
            # The result status can be long (e.g., stale input). Reserve the
            # toolbar for actions and put the entire status in a local strip.
            action.setVisible(False)
        elif widget is target:
            bar.insertWidget(action, _label('输出至', bar))

    status = lab.statusBar()
    status.setObjectName('workspaceStatus')
    status.setSizeGripEnabled(False)
    loaded = _label('当前外形 · 内置预设', status)
    loaded.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    status.addWidget(loaded, 1)
    result = QLabel(status)
    result.setObjectName('workspaceResultStatus')
    result.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    result.setAccessibleName('当前结构计算和回传状态')
    result.setMinimumWidth(190)
    status.addPermanentWidget(result)
    lab.setStyleSheet(lab.styleSheet() + '\n' + STYLE.read_text(encoding='utf-8'))

    def refresh():
        shape = lab.shape.currentText()
        external = (lab.shape.currentIndex() == (3 if graded else 2))
        current = getattr(lab, 'file' if graded else 'path', None) if external else None
        if current is not None:
            name = getattr(current, 'name', str(current))
            current_name = f'当前外形 · {name}'
        elif external:
            current_name = '当前外形 · 尚未读取'
        else:
            current_name = f'当前外形 · {shape}'
        if loaded.text() != current_name:
            loaded.setText(current_name)
            loaded.setToolTip(current_name)
        message = lab.hint.text()
        tone = 'ready' if send.isEnabled() else ('busy' if lab.job is not None else 'neutral')
        if '输入已变化' in message:
            tone = 'warn'
        if result.text() != message:
            result.setText(message)
            result.setToolTip(message)
        if result.property('tone') != tone:
            result.setProperty('tone', tone)
            result.style().unpolish(result)
            result.style().polish(result)
    timer = QTimer(lab)
    timer.setInterval(200)
    timer.timeout.connect(refresh)
    timer.start()
    lab.chrome_status_timer = timer
    refresh()
