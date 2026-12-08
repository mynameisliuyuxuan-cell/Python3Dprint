"""P2 scoped visual polish. No geometry, serialization or rendering changes."""
from pathlib import Path
from PyQt6.QtCore import QObject,QEvent,Qt,QTimer,QSize
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QWidget,QHBoxLayout,QPushButton,QToolBar,QLabel,QMenu,QSizePolicy
HERE=Path(__file__).resolve().parent


class Polish(QObject):
    def __init__(self,w):
        super().__init__(w);self.w=w;self.focus_fields={};self.last_state=None
        # QTabWidget uses the tallest hidden page's minimum hint by default.
        # Let scrollable inspectors shrink instead of pushing footer actions out.
        for widget in (w.tabs,w.edit_panel,w.inspector):
            widget.setMinimumHeight(0)
            widget.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
        w.inspector.setMinimumHeight(72)
        for field in w.findChildren(QWidget,'numberField'):
            field.spin.setAlignment(Qt.AlignmentFlag.AlignRight)
            field.unit_label.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
            field.unit_label.setFixedWidth(32)
            for target in (field.spin,field.spin.lineEdit()):
                self.focus_fields[target]=field;target.installEventFilter(self)
        icons={'打开模型':'folder-open','导出 STL':'download','重置视角':'rotate-ccw',
               '移':'move','转':'rotate-cw','缩':'maximize-2','阵':'grid-2x2','撤销':'undo-2','重做':'redo-2'}
        for toolbar in w.findChildren(QToolBar):
            toolbar.setIconSize(QSize(18,18))
            for action in toolbar.actions():
                if action.text() in icons:action.setIcon(QIcon(str(HERE/'icons'/'lucide'/(icons[action.text()]+'.svg'))))
        w.object_list.setStyleSheet('QListWidget#objectList::item {padding:5px 8px;min-height:18px;}')
        w.object_list.setFixedHeight(sum(w.object_list.sizeHintForRow(i) for i in range(3))+6)
        w.array_notice.setText('阵列写回原对象 A 或 B，另一输入保留；源文件不被修改')
        w.boolean_button.setText('计算加工预览')
        w.save_result_button.setText('导出结果 STL')
        w.slice_button.setText('送入切片设置')
        w.result_info.setObjectName('operationFeedback')
        w.result_info.setMinimumHeight(50)
        w.result_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        w.source_info.setObjectName('objectMeta')
        # Read the already connected example menu, rather than duplicating actions.
        example_menu=None
        for menu in w.findChildren(QMenu):
            if menu.title()=='实用测试模型':example_menu=menu;break
        self.empty=QWidget();row=QHBoxLayout(self.empty);row.setContentsMargins(0,0,0,4);row.setSpacing(4)
        for label,callback in (('打开工程',w.open_project),('导入 STL',lambda:w.import_slot('A'))):
            button=QPushButton(label);button.clicked.connect(callback);row.addWidget(button)
        sample=QPushButton('实用示例');row.addWidget(sample)
        if example_menu is not None:sample.clicked.connect(lambda:example_menu.exec(sample.mapToGlobal(sample.rect().bottomLeft())))
        else:sample.setEnabled(False)
        w.edit_panel.layout().insertWidget(1,self.empty)
        w.product_ui.ready.setText('开始模型加工：打开工程，或导入主体与工具')
        w.setStyleSheet(w.styleSheet()+'\n'+(HERE/'p2_polish.qss').read_text(encoding='utf-8'))
        self.timer=QTimer(self);self.timer.setInterval(160);self.timer.timeout.connect(self.sync);self.timer.start();self.sync()

    def eventFilter(self,obj,event):
        if event.type() in (QEvent.Type.FocusIn,QEvent.Type.FocusOut):
            field=self.focus_fields[obj];field.setProperty('focusActive',event.type()==QEvent.Type.FocusIn)
            field.style().unpolish(field);field.style().polish(field);field.update()
        return False

    def sync(self):
        w=self.w;self.empty.setVisible(not any(m is not None for m in w.sources.values()))
        text=w.result_info.text()
        if w.edit_future is not None:state='busy'
        elif text.startswith(('无法','运算失败')):state='error'
        elif w.result is not None:state='valid' if len(w.result.faces) else 'empty'
        else:state='pending'
        if state!=self.last_state:
            w.result_info.setProperty('resultState',state)
            w.result_info.style().unpolish(w.result_info);w.result_info.style().polish(w.result_info)
            self.last_state=state
        w.boolean_button.setText('计算中…' if w.edit_future is not None else '计算加工预览')


def install(w):w.p2_polish=Polish(w)
