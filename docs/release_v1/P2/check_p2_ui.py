from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json,sys
root=Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint');sys.path.insert(0,str(root/'1208'))
from PyQt6.QtWidgets import QApplication,QFileDialog,QToolButton
from PyQt6.QtCore import Qt,QPoint
from PyQt6.QtTest import QTest
from model_editor_1208 import ModelEditor
import mesh_tools_1208 as g
app=QApplication([]);w=ModelEditor();w._skip_discard_prompt=True;w.show();w.viewport.Initialize();QTest.qWait(100)
records=[]
try:
    w.mount_demo();w.edit_future.result(timeout=30);w.finish_job();w.auto_preview.setChecked(False)
    for width,height in ((1024,720),(1280,860),(1600,900)):
        w.resize(width,height);QTest.qWait(100)
        assert w.size().width()<=width and w.size().height()<=height
        for i in range(3):
            w.inspector.setCurrentIndex(i);app.processEvents()
            scroll=w.inspector.widget(i);scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
            assert w.use_button.isVisible() and w.save_result_button.isVisible() and w.slice_button.isVisible()
            for button in (w.use_button,w.save_result_button,w.slice_button):
                p=button.mapTo(w,QPoint())
                assert p.x()>=0 and p.y()>=0
                assert p.x()+button.size().width()<=w.size().width()
                assert p.y()+button.size().height()<=w.size().height()-w.statusBar().size().height(),(width,height,i,button.text(),p.y(),button.size().height(),w.size().height(),w.statusBar().size().height())
        records.append(dict(request=[width,height],actual=[w.size().width(),w.size().height()]))
    w.inspector.setCurrentIndex(0);w.transform_mode.setCurrentIndex(0)
    w.inspector.widget(0).verticalScrollBar().setValue(0);app.processEvents()
    field=w.fields['translation'][0];QTest.mouseClick(field.spin.lineEdit(),Qt.MouseButton.LeftButton);app.processEvents()
    assert field.property('focusActive') is True
    assert field.spin.suffix()=='' and field.unit_label.text()=='mm'
    with TemporaryDirectory() as temp:
        path=Path(temp)/'P2加工结果.stl'
        class Dialog(QFileDialog):
            def exec(self):return 1
            def selectedFiles(self):return [str(path)]
        with patch('editor_base_1208.QFileDialog',Dialog):w.save_mesh(True)
        mesh=g.read_mesh(path);assert mesh.is_volume
        w.set_source('A',mesh,'P2导出回读')
        w.send_to_slicer();w.generate_support();w.future.result(timeout=90);w.poll_support()
        assert len(w.layers)>0
        w.tabs.setCurrentWidget(w.playback_panel);w.seek_layer(2);w.toggle_playback();assert w.play_timer.isActive();w.pause_print()
        records.append(dict(pipeline=True,layers=len(w.layers),segments=w.layer_ends[-1]))
    print(json.dumps(dict(dpr=w.devicePixelRatioF(),checks=records),ensure_ascii=False),flush=True)
finally:w.close()
