from pathlib import Path
import sys, json
sys.path.insert(0,r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint\1208')
from model_editor_1208 import ModelEditor
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QPoint,QRect
from PyQt6.QtGui import QImage,QPainter
import vtk,numpy as np
from vtk.util.numpy_support import vtk_to_numpy
root=Path('final_ui_audit'); root.mkdir(exist_ok=True)
app=QApplication([]);w=ModelEditor();w._skip_discard_prompt=True
w.show();w.viewport.Initialize();app.processEvents()
def capture(name):
    app.processEvents();w.render_window.Render()
    read=vtk.vtkWindowToImageFilter();read.SetInput(w.render_window);read.ReadFrontBufferOff();read.Update()
    out=read.GetOutput();x,y,_=out.GetDimensions()
    p=np.flipud(vtk_to_numpy(out.GetPointData().GetScalars()).reshape(y,x,-1)).copy()
    frame=QImage(p.data,x,y,p.strides[0],QImage.Format.Format_RGB888).copy()
    shot=w.grab();paint=QPainter(shot)
    paint.drawImage(QRect(w.viewport.mapTo(w,QPoint()),w.viewport.size()),frame);paint.end()
    shot.save(str(root/(name+'.png')))
capture('01_empty')
w.mount_demo();w.edit_future.result(timeout=30);w.finish_job();w.auto_preview.setChecked(False)
w.inspector.setCurrentIndex(0);capture('02_transform')
w.inspector.setCurrentIndex(1);capture('03_boolean')
w.inspector.setCurrentIndex(2);capture('04_array')
w.send_to_slicer();capture('05_slice_settings')
w.generate_support();w.future.result(timeout=90);w.poll_support()
w.tabs.setCurrentWidget(w.playback_panel);w.seek_layer(max(1,len(w.layers)//2));capture('06_print_preview')
metrics=dict(layers=len(w.layers),segments=w.layer_ends[-1],screen_dpr=w.devicePixelRatioF(),window=[w.size().width(),w.size().height()])
w.load_image(Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint\1117\mount_rainier_depth.png'))
w.mode.setCurrentIndex(1);capture('07_image_relief')
w.close()
(root/'metrics.json').write_text(json.dumps(metrics,indent=2),encoding='utf-8')
print(metrics)
