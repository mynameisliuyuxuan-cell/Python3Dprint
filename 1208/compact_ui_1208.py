"""Single-inspector layout adapted from the user's reference image."""
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtWidgets import QToolBar,QToolButton,QButtonGroup,QLabel,QHBoxLayout,QPushButton,QWidget


def install(w):
    dock=w.product_ui.dock
    w.removeDockWidget(dock);dock.hide();w.product_ui.auto_hidden=False
    w.product_ui.objects_action.setVisible(False)
    # Reuse the same object list and properties, preserving every callback.
    w.object_list.setFixedHeight(122)
    outer=w.edit_panel.layout()
    outer.insertWidget(2,w.object_list)
    outer.insertWidget(3,w.source_info)
    w.tabs.tabBar().hide()
    old=w.findChild(QToolBar)
    actions=list(old.actions());old.hide()
    taskbar=QToolBar('工作流程',w);taskbar.setMovable(False)
    taskbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    w.addToolBar(Qt.ToolBarArea.TopToolBarArea,taskbar)
    for action in actions:
        if action.text()=='打开模型':taskbar.addAction(action)
    taskbar.addSeparator()
    group=QButtonGroup(taskbar);group.setExclusive(True)
    tasks=(('变换',w.edit_panel,0),('布尔加工',w.edit_panel,1),('阵列',w.edit_panel,2),
           ('图片浮雕',w.relief_panel,None),('切片',w.settings_panel,None),('打印预览',w.playback_panel,None))
    buttons=[]
    def go(page,tab):
        index=w.tabs.indexOf(page)
        if not w.tabs.isTabEnabled(index):return
        w.tabs.setCurrentWidget(page)
        if tab is not None:w.inspector.setCurrentIndex(tab)
    for label,page,tab in tasks:
        button=QToolButton();button.setText(label);button.setCheckable(True)
        button.setObjectName('workflowTask');group.addButton(button);taskbar.addWidget(button)
        button.clicked.connect(lambda checked=False,p=page,t=tab:go(p,t))
        buttons.append((button,page,tab))
    taskbar.addSeparator()
    for action in actions:
        if action.text() in ('导出 STL','重置视角'):taskbar.addAction(action)
    taskbar.addWidget(w.product_ui.camera_choice)
    w.product_ui.camera_choice.show()
    # Keep one canonical color selector and move its presentation with the model view.
    # A single widget retains the existing palette signals and user preferences.
    color_panel=QWidget(w.tabs);color_panel.setObjectName('modelColorControls')
    row=QHBoxLayout(color_panel);row.setContentsMargins(12,6,12,6);row.setSpacing(6)
    row.addWidget(QLabel('模型配色'));row.addWidget(w.color_mode,1);w.color_mode.show()
    color=QPushButton('选颜色');color.clicked.connect(w.color_action.trigger);row.addWidget(color)
    w.model_color_controls=color_panel;w.model_color_button=color
    def place_color_controls(*_):
        page=w.tabs.currentWidget()
        if page in (w.relief_panel,w.settings_panel):
            page.layout().insertWidget(0,color_panel);color_panel.show()
        else:color_panel.hide()
    w.tabs.currentChanged.connect(place_color_controls)
    place_color_controls()
    import_image=QPushButton('导入图片');import_image.clicked.connect(w.image_action.trigger)
    w.relief_panel.layout().insertWidget(0,import_image)
    viewmenu=w.menuBar().actions()[1].menu()
    for i,label in enumerate(('等轴测','俯视','前视','右视')):
        action=viewmenu.addAction(label)
        action.triggered.connect(lambda checked=False,index=i:w.product_ui.change_camera(index))
    quick=QToolBar('常用工具',w);quick.setMovable(False)
    w.addToolBar(Qt.ToolBarArea.LeftToolBarArea,quick)
    for text,tip,tab,mode in (('移','位置参数',0,0),('转','旋转参数',0,1),('缩','缩放参数',0,2),('阵','阵列参数',2,None)):
        action=quick.addAction(text);action.setToolTip(tip+'（打开参数，不直接拖动几何）')
        def select(checked=False,t=tab,m=mode):
            if w.tabs.currentWidget() is not w.edit_panel:return
            go(w.edit_panel,t)
            if m is not None:w.transform_mode.setCurrentIndex(m)
        action.triggered.connect(select)
    quick.addSeparator();quick.addAction('撤销',w.undo);quick.addAction('重做',w.redo)
    from final_ui_1208 import line_icon
    symbols={
      '移':'<path d="M12 3v18M3 12h18m-12-6 3-3 3 3m-6 12 3 3 3-3M6 9l-3 3 3 3m12-6 3 3-3 3"/>',
      '转':'<path d="M4 10a8 8 0 1 1 0 5M4 4v6h6"/>',
      '缩':'<path d="M4 20 20 4M4 13v7h7m2-16h7v7"/>',
      '阵':'<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>',
      '撤销':'<path d="m8 4-5 5 5 5M3 9h10a7 7 0 0 1 0 14"/>',
      '重做':'<path d="m16 4 5 5-5 5m5-5H11a7 7 0 0 0 0 14"/>'}
    for action in quick.actions():
        if action.text() in symbols:action.setIcon(line_icon(symbols[action.text()]))
    quick.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
    w.inspector.tabBar().hide()
    def sync(*_):
        for button,page,tab in buttons:
            button.setEnabled(w.tabs.isTabEnabled(w.tabs.indexOf(page)))
            button.setChecked(w.tabs.currentWidget() is page and (tab is None or w.inspector.currentIndex()==tab))
        color.setEnabled(w.color_action.isEnabled())
        editing=w.tabs.currentWidget() is w.edit_panel
        for action in quick.actions():
            if action.text() in ('移','转','缩','阵'):
                action.setEnabled(editing)
                action.setToolTip({'移':'位置参数','转':'旋转参数','缩':'缩放参数','阵':'阵列参数'}[action.text()]+
                    ('（模型加工）' if editing else '（仅模型加工；观察当前模型请用鼠标拖动、滚轮或顶部视角）'))
            elif action.text()=='撤销':action.setEnabled(editing and w.undo_button.isEnabled())
            elif action.text()=='重做':action.setEnabled(editing and w.redo_button.isEnabled())
    w.tabs.currentChanged.connect(sync)
    timer=QTimer(w);timer.setInterval(180);timer.timeout.connect(sync);timer.start();sync()
    w.compact_ui_timer=timer
    w.tabs.setMinimumWidth(368)
    w.edit_actors['result'].GetProperty().SetColor(.34,.62,.55)
    w.setStyleSheet(w.styleSheet()+'''
        QToolButton#workflowTask {padding:8px 14px;min-height:24px;border:1px solid transparent;}
        QToolButton#workflowTask:checked {background:#304C45;color:#A2DDCC;border-color:#456B60;}
        QToolButton#workflowTask:disabled {color:#737E8C;}
    ''')
    w.object_list.setStyleSheet('QListWidget#objectList::item {padding:4px 8px;min-height:20px;}')
    w.object_list.setFixedHeight(sum(w.object_list.sizeHintForRow(i) for i in range(3))+8)
