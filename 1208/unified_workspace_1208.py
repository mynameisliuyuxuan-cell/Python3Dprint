"""One shell for the editor and both computational pages; no nested event loop."""
from weakref import ref

from PyQt6.QtCore import Qt, QSignalBlocker, QObject, QEvent
from PyQt6.QtGui import QAction, QShortcut
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QTabBar, QStackedWidget, QToolBar


def guard_vtk_lifetime(view):
    """Qt parent destruction and the app can both close this native VTK view."""
    weak_view = ref(view)
    original = type(view).Finalize
    def finalize_once():
        widget = weak_view()
        if widget is None or getattr(widget, '_render_finalized', False):
            return
        widget._render_finalized = True
        widget.setUpdatesEnabled(False)
        widget._Timer.stop()
        window = widget.GetRenderWindow()
        interactor = window.GetInteractor()
        if interactor is not None:
            interactor.Disable()
            interactor.SetRenderWindow(None)
        original(widget)
    view.Finalize = finalize_once


class UnifiedWorkspace(QObject):
    labels = ('模型与切片', '周期多孔', '梯度多孔')

    def __init__(self, owner, factory):
        super().__init__(owner)
        self.owner, self.factory, self.pages = owner, factory, {}
        self.active = 0
        guard_vtk_lifetime(owner.viewport)
        editor = owner.takeCentralWidget()
        frame = QWidget(owner)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.nav = QTabBar(frame)
        self.nav.setAccessibleName('工作区导航')
        self.nav.setExpanding(False)
        self.nav.setDrawBase(True)
        for name in self.labels:
            self.nav.addTab(name)
        layout.addWidget(self.nav)
        self.stack = QStackedWidget(frame)
        self.stack.addWidget(editor)
        layout.addWidget(self.stack, 1)
        owner.setCentralWidget(frame)
        self.nav.currentChanged.connect(self.activate)
        self.tools = [t for t in owner.findChildren(QToolBar)
                      if t.windowTitle() in ('常用工具', '工作流程')]
        self.menus = [a for a in owner.menuBar().actions() if a.text() not in ('帮助', '多孔结构')]
        self.inactive_menus = []
        # Inspector is a main-window dock outside the stack; never overlay the labs.
        self.editor_dock = owner.experience.dock
        self.dock_visible = True
        QApplication.instance().installEventFilter(self)
        from workspace_chrome_1208 import install_workspace_chrome
        install_workspace_chrome(self, frame, layout)

    def eventFilter(self, obj, event):
        # A window-level Ctrl+Z / F must never operate a hidden editor.
        if self.active and event.type() == QEvent.Type.Shortcut:
            if isinstance(obj, (QAction, QShortcut)):
                parent = obj.parent()
                while parent is not None:
                    if parent in (self.stack.currentWidget(), self.nav):
                        return False
                    if parent is self.owner:
                        return True
                    parent = parent.parent()
        return False

    def activate(self, index):
        if index not in (0, 1, 2):
            return
        if index and index not in self.pages:
            page = self.factory(index == 2)
            if page is None:
                with QSignalBlocker(self.nav):
                    self.nav.setCurrentIndex(self.active)
                return
            self.pages[index] = page
            guard_vtk_lifetime(page.view)
            self.stack.addWidget(page)
        if index and not self.active:
            self.dock_visible = not self.editor_dock.isHidden()
            self.editor_dock.hide()
            self.inactive_menus = [(a,a.isEnabled()) for a in self.menus]
            for a, _ in self.inactive_menus:
                a.setEnabled(False)
        elif not index and self.active:
            self.editor_dock.setVisible(self.dock_visible)
            for a, was in self.inactive_menus:
                a.setEnabled(was)
            self.inactive_menus.clear()
        self.active = index
        with QSignalBlocker(self.nav):
            self.nav.setCurrentIndex(index)
        for t in self.tools:
            t.setVisible(not index)
        page = self.pages[index] if index else self.stack.widget(0)
        self.stack.setCurrentWidget(page)
        if index:
            self.owner.porous_window = page
        return page

    def busy(self):
        return any(p.job is not None for p in self.pages.values())

    def discard_sessions(self, *, closing=False):
        # Called after accepted project change or application shutdown, never on tab change.
        if not closing:
            self.activate(0)
        for p in self.pages.values():
            p.sync_timer.stop()
            if not closing:
                self.stack.removeWidget(p)
            p.close()
            if not closing:
                p.deleteLater()
        self.pages.clear()
        self.owner.porous_window = None
