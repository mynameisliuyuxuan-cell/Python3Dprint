"""Presentation-only adaptations. Geometry and project formats stay unchanged."""
from pathlib import Path
from PyQt6.QtCore import Qt,QTimer,QSignalBlocker,QSize
from PyQt6.QtGui import QIcon,QPixmap,QPainter,QColor
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (QDockWidget,QWidget,QVBoxLayout,QHBoxLayout,QLabel,
                            QToolButton,QButtonGroup,QComboBox,QSizePolicy)


def line_icon(path):
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="#b8c5d2" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{path}</g></svg>'
    image=QPixmap(36,36);image.fill(Qt.GlobalColor.transparent)
    painter=QPainter(image);QSvgRenderer(svg.encode()).render(painter);painter.end()
    return QIcon(image)


def install(w):
    w.setStyleSheet(w.styleSheet()+'\n'+Path(__file__).with_name('final_ui.qss').read_text(encoding='utf-8'))
    w.resize(1440,900)
    # Object selection is independent of the task inspector; signals remain intact.
    dock=QDockWidget('对象与输入',w)
    dock.setObjectName('objectsDock')
    dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
    body=QWidget();body.setObjectName('objectsPanel');col=QVBoxLayout(body)
    col.setContentsMargins(12,12,12,12);col.setSpacing(12)
    title=QLabel('模型加工');title.setObjectName('panelHeading');col.addWidget(title)
    note=QLabel('A 主体  →  B 工具  →  结果');note.setProperty('textRole','secondary');col.addWidget(note)
    w.object_list.setMinimumHeight(120);w.object_list.setMaximumHeight(16777215)
    w.object_list.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
    w.object_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    w.object_list.setTextElideMode(Qt.TextElideMode.ElideRight)
    col.addWidget(w.object_list,1)
    col.addWidget(w.source_info)
    hint=QLabel('选择对象后，在右侧修改属性\n工程保存参数，STL 仅导出几何')
    hint.setWordWrap(True);hint.setProperty('textRole','secondary');col.addWidget(hint)
    dock.setWidget(body);w.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea,dock)
    w.resizeDocks([dock],[232],Qt.Orientation.Horizontal)
    # Keep the original combo as the source of truth for code/tests/project loading.
    parent=w.operation.parentWidget();layout=parent.layout()
    index=layout.indexOf(w.operation)
    choices=QWidget();row=QHBoxLayout(choices);row.setContentsMargins(0,0,0,0);row.setSpacing(4)
    group=QButtonGroup(choices);group.setExclusive(True)
    for i,label in enumerate(('并集','差集','交集')):
        button=QToolButton();button.setText(label);button.setCheckable(True)
        button.setObjectName('booleanChoice');button.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        group.addButton(button,i);row.addWidget(button)
    direction=QComboBox();direction.addItems(('A − B · 从主体扣除工具','B − A · 从工具扣除主体'))
    direction.setToolTip('差集有方向；调换方向会得到不同结果')
    layout.insertWidget(index,choices);layout.insertWidget(index+1,direction);w.operation.hide()
    def sync(*_):
        source=w.operation.currentIndex();selected=0 if source==0 else 2 if source==3 else 1
        with QSignalBlocker(group):group.button(selected).setChecked(True)
        with QSignalBlocker(direction):direction.setCurrentIndex(1 if source==2 else 0)
        direction.setVisible(selected==1)
    def choose(index):
        w.operation.setCurrentIndex(0 if index==0 else 3 if index==2 else 1+direction.currentIndex())
    group.idClicked.connect(choose)
    direction.currentIndexChanged.connect(lambda index:w.operation.setCurrentIndex(1+index))
    w.operation.currentIndexChanged.connect(sync);sync()
    w.boolean_choices=group;w.boolean_direction=direction
    # Collapsible properties preserve the original inner layout and controls.
    for page,title in ((w.inspector.widget(0),'精确变换与对齐'),(w.inspector.widget(1),'布尔运算与加工工具'),
                       (w.inspector.widget(2),'阵列参数')):
        content=page.widget();old=content.layout();inner=QWidget();inner.setLayout(old)
        outer=QVBoxLayout(content);outer.setContentsMargins(0,0,0,0);outer.setSpacing(4)
        toggle=QToolButton();toggle.setObjectName('foldHeading');toggle.setText(title)
        toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toggle.setArrowType(Qt.ArrowType.DownArrow);toggle.setCheckable(True);toggle.setChecked(True)
        def fold(checked,b=toggle,target=inner):
            target.setVisible(checked);b.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)
        toggle.toggled.connect(fold);outer.addWidget(toggle);outer.addWidget(inner,1)
    icons={
        '打开模型':'<path d="M3 7V4h6l2 3h10l-3 13H4L3 7Z"/>',
        '导入图片':'<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8" cy="8" r="1.5"/><path d="m3 17 6-6 4 4 3-3 5 5"/>',
        '导出 STL':'<path d="M12 3v12m-4-4 4 4 4-4M4 16v5h16v-5"/>',
        '重置视角':'<path d="M4 10a8 8 0 1 1 0 5M4 4v6h6"/>'}
    from PyQt6.QtWidgets import QToolBar
    toolbar=w.findChild(QToolBar);toolbar.setIconSize(QSize(18,18))
    for action in toolbar.actions():
        if action.text() in icons:action.setIcon(line_icon(icons[action.text()]))
    w.tabs.setTabText(w.tabs.indexOf(w.edit_panel),'模型加工')
    w.tabs.setTabText(w.tabs.indexOf(w.relief_panel),'图片浮雕')
    w.tabs.setTabText(w.tabs.indexOf(w.settings_panel),'切片设置')
    w.tabs.setTabText(w.tabs.indexOf(w.playback_panel),'打印预览')
    w.renderer.SetBackground(.082,.094,.114);w.renderer.SetBackground2(.105,.122,.145)
    w.bed_grid.GetProperty().SetColor(.20,.24,.29)
    w.renderer.GetActiveCamera().SetParallelProjection(True)
    count=QLabel();unit=QLabel('mm');phase=QLabel();snapshot=QLabel()
    for label in (snapshot,count,unit,phase):w.statusBar().addPermanentWidget(label)
    def status():
        for i in range(w.object_list.count()):
            item=w.object_list.item(i);item.setToolTip(item.text())
        count.setText(f'输入 {sum(m is not None for m in w.sources.values())} / 2')
        editing=w.tabs.currentWidget() is w.edit_panel
        if w.edit_future is not None:state='加工计算中'
        elif w.future is not None:state='切片计算中'
        elif w.relief_future is not None:state='浮雕生成中'
        elif w.play_timer.isActive():state='路径播放中'
        elif editing and w.result is not None:state='预览就绪' if len(w.result.faces) else '空结果'
        elif editing and not any(m is not None for m in w.sources.values()):state='等待载入'
        elif editing and w.result_info.text().startswith(('无法','运算失败')):state='加工失败'
        else:state='待操作'
        phase.setText(w.experience.status_text().split(' · ')[0] if getattr(w,'experience',None) else state)
        revision=getattr(w,'_ui_slice_revision',None)
        stale = w.editor_slice_stale() if getattr(w,'experience',None) else revision is not None and revision!=w.revision
        snapshot.setText('切片模型需更新' if stale else '')
    timer=QTimer(w);timer.setInterval(250);timer.timeout.connect(status);timer.start();status()
    w.final_ui_timer=timer
    for button in (w.use_button,w.save_result_button,w.slice_button):button.setMinimumHeight(32)
    w.slice_button.setToolTip('使用当前加工结果；没有结果时使用选中输入。整体居中落地后进入切片设置')

    from product_ui_1208 import install as install_product
    install_product(w)

    from compact_ui_1208 import install as install_compact
    install_compact(w)

    from p2_polish_1208 import install as install_p2
    install_p2(w)

    from viewport_style_1208 import install as install_viewport
    install_viewport(w)
