from pathlib import Path
import sys,json
sys.path.insert(0,r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint\1208')
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from model_editor_1208 import ModelEditor
app=QApplication([]);w=ModelEditor();w._skip_discard_prompt=True;w.show();w.viewport.Initialize()
QTest.qWait(150)
assert w.product_ui.axes.GetEnabled()
assert w.product_ui.cube.GetEnabled()
w.mount_demo();w.edit_future.result(timeout=30);w.finish_job();w.auto_preview.setChecked(False)
before=w.sources['A'].vertices.copy()
for i in range(4):w.product_ui.change_camera(i)
assert (before==w.sources['A'].vertices).all()
sizes=[]
for width,height in ((1024,720),(1280,860),(1600,900)):
    w.resize(width,height);QTest.qWait(50)
    sizes.append([width,height,w.size().width(),w.size().height(),w.product_ui.dock.isVisible()])
    assert w.size().width()<=width and w.size().height()<=height
for c in w.fields['translation']:
    assert c.unit_label.text()=='mm'
print(json.dumps(dict(dpr=w.devicePixelRatioF(),sizes=sizes,navigation=True),ensure_ascii=False))
w.close()
