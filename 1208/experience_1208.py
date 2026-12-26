"""P4 session workflow. Keeps mesh algorithms and project serialization in the base workbench."""
from pathlib import Path
import os
import sys
import math
from PyQt6.QtCore import Qt, QSettings, QTimer, QSize, QStandardPaths
from PyQt6.QtGui import QIcon, QGuiApplication
from PyQt6.QtWidgets import (QApplication,QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QListWidget,QListWidgetItem,QFileDialog,QMessageBox,QMenu,QDockWidget,QProgressBar)
from workbench_1208 import ModelEditor as Workbench

HERE=Path(__file__).resolve().parent
LIBRARY=HERE/'samples'/'实用测试模型'
EXAMPLES=(('01','L 形安装支架','支架安装孔 · 多工具打孔与差集'),
          ('02','电子盒外壳','外壳开接口 · 检查壁厚与接口贯通'),
          ('03','六孔法兰盘','环形阵列 · 六孔工具与布尔加工'),
          ('04','理线夹','圆槽与安装孔 · 组合刀具加工'),
          ('05','加筋支架','连接加强筋 · 布尔并集'),
          ('06','半圆管托','保留相交体 · 交集裁形'))

def template_path(path):
    return Path(path).resolve().is_relative_to(LIBRARY.resolve())

class RecentProjects:
    def __init__(self,settings): self.settings=settings
    def paths(self):
        values=self.settings.value('recent/projects',[])
        if isinstance(values,str):values=[values]
        if not isinstance(values,(list,tuple)):return []
        return [str(p) for p in values][:10]
    def add(self,path):
        path=str(Path(path).resolve())
        self.settings.setValue('recent/projects',[path]+[p for p in self.paths() if p.casefold()!=path.casefold()][:9])
    def remove(self,path): self.settings.setValue('recent/projects',[p for p in self.paths() if p!=str(path)])
    def clear(self): self.settings.remove('recent/projects')

class ExampleLibrary(QDialog):
    def __init__(self,w):
        super().__init__(w);self.w=w
        self.setWindowTitle('LayerLab · 内置示例模型库');self.resize(820,650)
        layout=QVBoxLayout(self)
        note=QLabel('以模板打开；修改后请另存工程，原始示例始终保留。');note.setWordWrap(True);layout.addWidget(note)
        from example_grid_1208 import ExampleGrid
        self.list=ExampleGrid()
        for prefix,title,description in EXAMPLES:
            paths=list(LIBRARY.glob(prefix+'*/*.meshwork'))
            if not paths:continue
            item=QListWidgetItem(QIcon(str(HERE/'assets/examples'/(prefix+'.png'))),f'{title}\n{description}')
            item.setData(Qt.ItemDataRole.UserRole,str(paths[0]));item.setToolTip(description)
            item.setData(Qt.ItemDataRole.UserRole+1,title);item.setData(Qt.ItemDataRole.UserRole+2,description)
            item.setSizeHint(QSize(240,232));self.list.addItem(item)
        layout.addWidget(self.list)
        row=QHBoxLayout();row.addStretch();close=QPushButton('关闭');close.clicked.connect(self.reject)
        open_button=QPushButton('打开选中示例');open_button.setObjectName('primary');open_button.clicked.connect(self.open_selected)
        row.addWidget(close);row.addWidget(open_button);layout.addLayout(row)
        self.list.itemDoubleClicked.connect(lambda _:self.open_selected())
        if self.list.count():self.list.setCurrentRow(0)
    def open_selected(self):
        item=self.list.currentItem()
        if item and self.w.open_test_model(Path(item.data(Qt.ItemDataRole.UserRole))):self.accept()

class Experience:
    def __init__(self,w,settings):
        self.w,self.settings=w,settings;self.recent=RecentProjects(settings);self.info_key=None
        self.dock=next(d for d in w.findChildren(QDockWidget) if d.widget() is w.tabs)
        self.recent_menu=QMenu('最近工程',w);self.recent_menu.aboutToShow.connect(self.refresh_recent)
        file_menu=w.menuBar().actions()[0].menu();file_menu.addSeparator();file_menu.addMenu(self.recent_menu)
        file_menu.addAction('内置示例模型库…',self.show_library)
        for menu in w.findChildren(QMenu):
            if menu.title()=='实用测试模型':menu.menuAction().setVisible(False)
        for button in w.p2_polish.empty.findChildren(QPushButton):
            if button.text()=='实用示例':button.clicked.disconnect();button.clicked.connect(self.show_library)
        recent=QPushButton('最近工程');recent.setMenu(self.recent_menu);w.p2_polish.empty.layout().addWidget(recent)
        self.boards=[]
        for panel in (w.edit_panel,w.settings_panel,w.playback_panel):
            label=QLabel();label.setWordWrap(True);label.setProperty('textRole','secondary')
            panel.layout().insertWidget(0,label);self.boards.append(label)
        self.progress=QProgressBar();self.progress.setRange(0,0);self.progress.setFixedHeight(5);self.progress.setTextVisible(False)
        w.edit_panel.layout().insertWidget(1,self.progress)
        self.cancel_edit=QPushButton('取消加工结果');self.cancel_edit.setToolTip('不强行中断几何内核；取消后丢弃结果，计算退出前不能提交新任务')
        self.cancel_edit.clicked.connect(w.cancel_edit);w.edit_panel.layout().insertWidget(2,self.cancel_edit)
        self.slice_progress=QProgressBar();self.slice_progress.setRange(0,0);self.slice_progress.setFixedHeight(5);self.slice_progress.setTextVisible(False)
        w.settings_panel.layout().insertWidget(1,self.slice_progress)
        self.resend=QPushButton('更新切片模型（结果或选中输入）');self.resend.clicked.connect(w.send_to_slicer)
        self.resend.setToolTip('已有加工结果优先；否则转交当前选中输入。需要加工效果时请先重新计算。')
        w.settings_panel.layout().insertWidget(1,self.resend)
        w.source_info.setTextFormat(Qt.TextFormat.PlainText)
        try:self.restore_preferences()
        except (TypeError,ValueError,OverflowError):
            self.clamp_window();w.statusBar().showMessage('部分用户设置无效，已采用默认值')
        self.refresh_recent()
        self.timer=QTimer(w);self.timer.setInterval(200);self.timer.timeout.connect(self.sync);self.timer.start();self.sync()

    def directory(self):
        default=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or str(Path.home()))
        if not default.is_dir():default=Path.home()
        value=Path(str(self.settings.value('files/directory',str(default))))
        internal=value.resolve().is_relative_to(HERE.resolve()) or getattr(sys,'frozen',False) and value.resolve().is_relative_to(Path(sys._MEIPASS))
        return str(value if value.is_dir() and not internal else default)
    def remember_directory(self,path):
        directory=Path(path).resolve().parent
        if directory.is_relative_to(HERE.resolve()) or getattr(sys,'frozen',False) and directory.is_relative_to(Path(sys._MEIPASS)):return
        self.settings.setValue('files/directory',str(directory))
    def refresh_recent(self):
        self.recent_menu.clear()
        for path in self.recent.paths():
            exists=Path(path).is_file()
            action=self.recent_menu.addAction(Path(path).name+(' · 文件不存在' if not exists else ''))
            action.setToolTip(path);action.triggered.connect(lambda checked=False,p=path:self.w.open_recent(p))
        if not self.recent.paths():self.recent_menu.addAction('暂无最近工程').setEnabled(False)
        self.recent_menu.addSeparator();action=self.recent_menu.addAction('清除历史记录');action.setEnabled(bool(self.recent.paths()))
        action.triggered.connect(self.clear_recent)
    def clear_recent(self):self.recent.clear();self.refresh_recent()
    def show_library(self):
        dialog=ExampleLibrary(self.w);dialog.setStyleSheet(self.w.styleSheet());dialog.exec()
    def workspace(self):
        w=self.w
        if w.tabs.currentWidget() is w.edit_panel:return ('transform','boolean','array')[w.inspector.currentIndex()]
        return 'relief' if w.tabs.currentWidget() is w.relief_panel else 'preview' if w.tabs.currentWidget() is w.playback_panel else 'slice'
    def restore_preferences(self):
        w=self.w;s=self.settings
        geometry=s.value('window/geometry')
        if geometry is not None:w.restoreGeometry(geometry)
        self.clamp_window()
        width=s.value('window/inspectorWidth',368,type=int)
        w.resizeDocks([self.dock],[max(368,min(width,520))],Qt.Orientation.Horizontal)
        workspace=s.value('view/workspace','transform')
        if workspace in ('transform','boolean','array'):
            w.tabs.setCurrentWidget(w.edit_panel);w.inspector.setCurrentIndex(('transform','boolean','array').index(workspace))
        elif workspace=='relief':w.tabs.setCurrentWidget(w.relief_panel)
        elif w.tabs.isTabEnabled(w.tabs.indexOf(w.settings_panel)):w.tabs.setCurrentWidget(w.settings_panel)
        color=s.value('view/color',w.color_mode.currentText());index=w.color_mode.findText(str(color))
        if index>=0:w.color_mode.setCurrentIndex(index)
        color=s.value('view/customColor',None)
        if isinstance(color,(list,tuple)) and len(color)==3:
            rgb=[float(c) for c in color]
            if all(math.isfinite(c) and 0<=c<=1 for c in rgb):w.actor.GetProperty().SetColor(*rgb)
        w.model_overlay.setChecked(s.value('view/overlay',True,type=bool))
        index=s.value('view/layerMode',0,type=int)
        if 0<=index<w.layer_mode.count():w.layer_mode.setCurrentIndex(index)
        for role,checkbox in w.path_toggles.items():checkbox.setChecked(s.value('view/path/'+role,True,type=bool))
    def clamp_window(self):
        w=self.w;screen=QGuiApplication.screenAt(w.frameGeometry().center()) or QGuiApplication.primaryScreen()
        rect=screen.availableGeometry()
        w.resize(min(w.size().width(),rect.width()-16),min(w.size().height(),rect.height()-48))
        w.move(max(rect.left(),min(w.x(),rect.right()-w.frameGeometry().width()+1)),
               max(rect.top(),min(w.y(),rect.bottom()-w.frameGeometry().height()+1)))
    def save_preferences(self):
        w=self.w;s=self.settings
        s.setValue('window/geometry',w.saveGeometry());s.setValue('window/inspectorWidth',self.dock.width())
        s.setValue('view/workspace',self.workspace());s.setValue('view/color',w.color_mode.currentText())
        s.setValue('view/customColor',list(w.actor.GetProperty().GetColor()))
        s.setValue('view/overlay',w.model_overlay.isChecked());s.setValue('view/layerMode',w.layer_mode.currentIndex())
        for role,checkbox in w.path_toggles.items():s.setValue('view/path/'+role,checkbox.isChecked())
        s.sync()
    def status_text(self):
        w=self.w
        if w.edit_future is not None:processing='正在结束加工，结果将丢弃' if w._discard_edit else '加工计算中'
        elif w.result is not None:
            processing='空结果' if not len(w.result.faces) else '加工预览有效' if w.result.is_volume else '实体不合法 · 请检查网格'
        elif w.result_info.text().startswith('无法完成'):processing='加工失败'
        elif w.result_info.text().startswith('加工已取消'):processing='加工已取消'
        elif not any(m is not None for m in w.sources.values()):processing='等待输入'
        elif w._preview_outdated:processing='加工结果过期 · 请重新计算'
        else:processing='等待加工'
        state=w._slice_state
        slicing={'waiting':'待切片','working':'切片计算中','complete':'切片完成','empty':'切片完成 · 无挤出路径',
                 'error':'切片失败','cancelled':'切片已取消','stale':'切片结果过期 · 请重新切片'}[state]
        if w.editor_slice_stale():slicing='切片模型需要更新'
        return processing+' · '+slicing
    def model_text(self):
        w=self.w;row=w.object_list.currentRow();key='result' if row==2 else w.selected()
        mesh=w.result if key=='result' else w.world[key]
        role={'A':'主体 A','B':'工具 B','result':'加工结果'}[key]
        if mesh is None:return role+' · 未载入'
        name=w.result_title or '加工结果' if key=='result' else w.names[key]
        if not len(mesh.faces):return f'{role} · {name}\n空网格 · 0 个三角面 · 体积不适用'
        size=' / '.join(f'{axis} {v:.2f}' for axis,v in zip('XYZ',mesh.extents))+' mm'
        valid=bool(mesh.is_volume) and math.isfinite(float(mesh.volume)) and mesh.volume>0
        condition='封闭实体' if valid else '封闭性或朝向异常' if mesh.is_watertight else '非封闭网格'
        volume=f'体积 {mesh.volume:,.2f} mm³' if valid else '体积不适用'
        return f'{role} · {name}\n{size}\n{len(mesh.faces):,} 个三角面 · {condition}\n{volume}'
    def sync(self):
        w=self.w;text=self.status_text()
        for label in self.boards:label.setText(text)
        self.progress.setVisible(w.edit_future is not None)
        self.slice_progress.setVisible(w.future is not None)
        self.cancel_edit.setVisible(w.edit_future is not None);self.cancel_edit.setEnabled(not w._discard_edit)
        self.resend.setVisible(w.editor_slice_stale())
        token=(w.revision,w.object_list.currentRow(),id(w.result),tuple(id(m) for m in w.world.values()))
        if token!=self.info_key:self.info_key=token;self.info_text=self.model_text()
        if w.source_info.text()!=self.info_text:w.source_info.setText(self.info_text)
        if w.editor_slice_stale():
            w.generate_button.setEnabled(False)
            w.pause_print()

class ModelEditor(Workbench):
    def __init__(self,settings=None):
        self.experience=None;self._slice_origin=None;self._slice_revision=None;self._result_epoch=0;self._slice_epoch=0;self._slice_task_epoch=None
        self._slice_state='waiting';self._preview_outdated=False;self._discard_edit=False;self._template_source=None
        super().__init__()
        if settings is None:
            path=os.environ.get('LAYERLAB_SETTINGS_FILE')
            settings=QSettings(path,QSettings.Format.IniFormat) if path else QSettings('LayerLab','Course')
        self.experience=Experience(self,settings)
        import runtime_dependencies_1208 as runtime
        runtime.apply(self)
        self.menuBar().actions()[0].menu().addAction('外部依赖设置…',lambda:runtime.show_dialog(self))
        from material_library_1208 import install
        install(self)
        import porous_1208
        porous_1208.install(self)
        import access_1208
        access_1208.install(self)
    def showEvent(self,event):
        super().showEvent(event)
        if self.experience:QTimer.singleShot(0,self.experience.clamp_window)
    def open_recent(self,path):
        path=Path(path)
        if not path.is_file():
            self.experience.recent.remove(str(path));self.experience.refresh_recent()
            QMessageBox.warning(self,'最近工程不存在',f'{path}\n文件已移动或删除；已移除这条失效记录。');return False
        if self.confirm_discard():return self.load_project(path)
        return False
    def open_project(self):
        name,_=QFileDialog.getOpenFileName(self,'打开加工工程',self.experience.directory(),'加工工程 (*.meshwork)')
        if name and self.confirm_discard():return self.load_project(Path(name))
        return False
    def open_test_model(self,path):
        if self.confirm_discard():return self.load_project(Path(path))
        return False
    def load_project(self,path):
        if self.porous_busy():return False
        revision=self.revision;super().load_project(Path(path))
        if self.revision==revision:return False
        if hasattr(self,"workspace"):self.workspace.discard_sessions()
        if self.editor_slice_stale():self.invalidate_support()
        self._preview_outdated=False
        if template_path(path):
            self._template_source=Path(path);self.project_path=None;self.dirty=False
            from mesh_tools_1208 import describe
            self.result_info.setText('示例模板 · 修改后请另存工程\n'+(describe(self.result) if self.result is not None else '尚未计算加工结果'))
        else:
            self._template_source=None
            if self.experience:self.experience.recent.add(path);self.experience.remember_directory(path)
        return True
    def save_project(self,save_as=False):
        if not self.experience:return super().save_project(save_as)
        path=self.project_path
        if save_as or path is None or template_path(path):
            suggested=Path(self.experience.directory())/((self._template_source.stem if self._template_source else '模型加工')+'.meshwork')
            name,_=QFileDialog.getSaveFileName(self,'另存加工工程',str(suggested),'加工工程 (*.meshwork)')
            if not name:return False
            path=Path(name)
            if not path.suffix:path=path.with_suffix('.meshwork')
        if path.suffix.lower()!='.meshwork' or template_path(path):
            QMessageBox.warning(self,'请选择其他保存位置','工程须使用 .meshwork；内置示例目录只读，请另存到自己的目录。');return False
        previous=self.project_path;self.project_path=path
        success=super().save_project(False)
        if success:
            self._template_source=None;self.experience.recent.add(path);self.experience.remember_directory(path)
        else:self.project_path=previous
        return success
    def import_slot(self,key):
        directory=self.experience.directory() if self.experience else str(HERE)
        name,_=QFileDialog.getOpenFileName(self,f'载入模型 {key}',directory,'三维网格 (*.stl *.obj)')
        if name:self.load_slot(key,Path(name))
    def load_slot(self,key,path):
        super().load_slot(key,path)
        if self.experience:self.experience.remember_directory(path)
    def import_image(self):
        name,_=QFileDialog.getOpenFileName(self,'导入图片',self.experience.directory(),'图片 (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)')
        if name:self.load_image(Path(name))
    def load_image(self,path):
        super().load_image(path)
        if self.experience:self.experience.remember_directory(path)
    def editor_slice_stale(self):
        return self._slice_origin=='editor' and self._slice_revision!=(getattr(self,'revision',None),self._result_epoch)
    def invalidate_result(self,*args):
        self._preview_outdated=self._preview_outdated or getattr(self,'result',None) is not None
        super().invalidate_result(*args)
        if self.editor_slice_stale():self.invalidate_support();self._slice_state='stale'
    def restore_state(self,state):
        super().restore_state(state)
        if self.editor_slice_stale():self.invalidate_support();self._slice_state='stale'
    def display_mesh(self,*args,**kwargs):
        self._slice_origin='external';self._slice_revision=None;self._ui_slice_revision=None
        super().display_mesh(*args,**kwargs);self._slice_state='waiting'
    def send_to_slicer(self):
        if self.undo_result_mesh() is None and self.sources[self.selected()] is None:return
        super().send_to_slicer();self._slice_origin='editor';self._slice_revision=(self.revision,self._result_epoch);self._slice_state='waiting'
    def invalidate_support(self):
        self._slice_epoch+=1
        if getattr(self,'layers',[]) or getattr(self,'future',None) is not None:self._slice_state='stale'
        super().invalidate_support()
    def generate_support(self):
        if self.editor_slice_stale():
            self.support_summary.setText('加工模型已变化，旧路径已清除。请重新加工并送入切片，或主动转交当前选中输入。');return
        super().generate_support()
        if self.future is not None:self._slice_task_epoch=self._slice_epoch;self._slice_state='working'
    def poll_support(self):
        if self.future is None or not self.future.done():return
        future=self.future
        if self._slice_task_epoch!=self._slice_epoch:self.cancel_event.set()
        canceled=self.cancel_event.is_set();error=None if canceled else future.exception()
        super().poll_support()
        self._slice_state='stale' if self.editor_slice_stale() else 'cancelled' if canceled else 'error' if error else 'complete' if self.layers else 'empty'
    def toggle_playback(self):
        if self.editor_slice_stale():self.invalidate_support();return
        super().toggle_playback()
    def cancel_edit(self):
        if self.edit_future is None:return
        self._discard_edit=True;self.revision+=1;self.auto_timer.stop();self.edit_future.cancel()
        if self.editor_slice_stale():self.invalidate_support()
    def finish_job(self):
        if self.edit_future is None or not self.edit_future.done():return
        if self._discard_edit:
            self.edit_future=None;self.edit_timer.stop();self._discard_edit=False
            self.result_info.setText('加工已取消 · 结果未应用');self.update_result_buttons();self.update_visibility();return
        super().finish_job()
        if self.result is not None:
            self._preview_outdated=False;self._result_epoch+=1
            if self.editor_slice_stale():self.invalidate_support();self._slice_state='stale'
    def generate_relief(self):
        from runtime_dependencies_1208 import ai_available,local_dpt
        if self.mode.currentIndex()==0 and (not ai_available() or local_dpt(self.experience.settings) is None):
            QMessageBox.information(self,'照片深度功能未就绪','基础版支持灰度高度图浮雕。照片深度需使用源码环境、可选 AI 依赖及已有 DPT 权重；不会自动下载。')
            return
        super().generate_relief()
    def finish_relief(self):
        if self.relief_future is None:return
        super().finish_relief()
        self.viewport_style.apply();self.viewport.update()
    def porous_busy(self):
        if hasattr(self,"workspace") and self.workspace.busy():
            self.statusBar().showMessage("多孔计算正在运行，请完成或取消该任务后再操作",5000);return True
        return False
    def new_project(self):
        if self.porous_busy():return
        revision=self.revision;super().new_project()
        if self.revision!=revision:
            if hasattr(self,"workspace"):self.workspace.discard_sessions()
            self.invalidate_support();self._slice_origin=None;self._slice_revision=None;self._ui_slice_revision=None;self._slice_state='waiting'
            self._template_source=None;self.current_path=None;self.mapper.SetInputData(None);self.actor.VisibilityOff()
            self._preview_outdated=False;self.tabs.setCurrentWidget(self.edit_panel);self.update_visibility()
    def closeEvent(self,event):
        if self.porous_busy():event.ignore();return
        visible=self.isVisible();super().closeEvent(event)
        if event.isAccepted():
            # Closing a Qt window hides it, but does not delete it. All recurring
            # UI observers must stop before further application events arrive.
            for timer in self.findChildren(QTimer):
                timer.stop()
            if hasattr(self,"workspace"):
                QApplication.instance().removeEventFilter(self.workspace)
                self.workspace.discard_sessions(closing=True)
            if visible and self.experience:
                self.experience.save_preferences()

def main():
    app=QApplication(sys.argv)
    import access_1208
    app.setQuitOnLastWindowClosed(False)
    if not access_1208.unlock():
        return 0
    app.setQuitOnLastWindowClosed(True)
    w=ModelEditor();w.show();w.viewport.Initialize()
    try:
        return app.exec()
    finally:
        from PyQt6 import sip
        if not sip.isdeleted(w):
            sip.delete(w)
