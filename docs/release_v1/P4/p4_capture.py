from pathlib import Path
import sys,os,json,hashlib
import numpy as np
ROOT=Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint');sys.path.insert(0,str(ROOT/'1208'))
OUT=ROOT/'docs/release_v1/P4';OUT.mkdir(exist_ok=True);os.environ['LAYERLAB_SETTINGS_FILE']=str(OUT/'capture_preferences.ini')
from PyQt6.QtWidgets import QApplication,QFileDialog
from PyQt6.QtCore import QPoint,QRect,Qt,QSize
from PyQt6.QtGui import QImage,QPainter
from PyQt6.QtTest import QTest
from unittest.mock import patch
from model_editor_1208 import ModelEditor
from experience_1208 import LIBRARY,ExampleLibrary,EXAMPLES
import mesh_tools_1208 as g
import vtk
from vtk.util.numpy_support import vtk_to_numpy
app=QApplication([]);w=ModelEditor();w._skip_discard_prompt=True;w.resize(1440,900);w.show();w.viewport.Initialize();QTest.qWait(350)
after=OUT/'after';after.mkdir(exist_ok=True);records={}
def frame():
    app.processEvents();w.render_window.Render();rd=vtk.vtkWindowToImageFilter();rd.SetInput(w.render_window);rd.ReadFrontBufferOff();rd.Update()
    x,y,_=rd.GetOutput().GetDimensions();p=np.flipud(vtk_to_numpy(rd.GetOutput().GetPointData().GetScalars()).reshape(y,x,-1)).copy()
    return QImage(p.data,x,y,p.strides[0],QImage.Format.Format_RGB888).copy()
def shot(name):
    QTest.qWait(360);f=frame();image=w.grab();p=QPainter(image);p.drawImage(QRect(w.viewport.mapTo(w,QPoint()),w.viewport.size()),f);p.end();image.save(str(after/(name+'.png')))
def render_case(name,mesh):
    before=json.loads((ROOT/'docs/release_v1/P3/after'/(name+'.json')).read_text())
    w.view_mode.setCurrentIndex(2);w.result=mesh;w.edit_actors['result'].GetMapper().SetInputData(g.to_vtk(mesh));w.update_visibility()
    c=w.renderer.GetActiveCamera();v=before['camera'];c.SetPosition(*v['position']);c.SetFocalPoint(*v['focal']);c.SetViewUp(*v['up']);c.SetParallelScale(v['scale']);c.SetParallelProjection(v['parallel']);w.renderer.ResetCameraClippingRange()
    image=frame();assert list(w.render_window.GetSize())==before['viewport'],(name,w.render_window.GetSize(),before['viewport'])
    image.save(str(after/(name+'.png')))
    for key,value in [('vertices_sha',hashlib.sha256(mesh.vertices.tobytes()).hexdigest()),('faces_sha',hashlib.sha256(mesh.faces.tobytes()).hexdigest()),('bounds',mesh.bounds.tolist()),('volume',float(mesh.volume))]:assert before[key]==value,(name,key)
    records[name]=dict(camera=v,viewport=list(w.render_window.GetSize()),geometry_identical=True,faces=len(mesh.faces))
w.new_project();shot('ui_01_empty')
w.mount_demo();w.edit_future.result(timeout=30);w.finish_job();w.auto_preview.setChecked(False);render_case('01_plate',w.result)
for prefix,name in [('01','02_bracket'),('03','03_flange'),('02','04_shell')]:
    w.load_project(next(LIBRARY.glob(prefix+'*/*.meshwork')));render_case(name,w.result)
render_case('05_relief',g.read_mesh(ROOT/'1117/mount_rainier_relief.stl'))
# Create all six thumbnails from actual template result actors, then shrink the raw framebuffer.
assets=ROOT/'1208/assets/examples';assets.mkdir(parents=True,exist_ok=True)
for prefix,title,description in EXAMPLES:
    w.load_project(next(LIBRARY.glob(prefix+'*/*.meshwork')));w.view_mode.setCurrentIndex(2);w.frame_editor()
    frame().scaled(QSize(480,360),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation).save(str(assets/(prefix+'.png')))
    records['template_'+prefix]=dict(name=title,faces=len(w.result.faces),source_sha=hashlib.sha256(w._template_source.read_bytes()).hexdigest())
library=ExampleLibrary(w);library.setStyleSheet(w.styleSheet());library.show();QTest.qWait(250);library.grab().save(str(after/'ui_library.png'));library.close()
w.mount_demo();w.edit_future.result(timeout=30);w.finish_job();w.auto_preview.setChecked(False)
for i,name in enumerate(('ui_02_transform','ui_03_boolean','ui_04_array')):
    w.inspector.setCurrentIndex(i);shot(name)
# Export through the actual original save_mesh implementation.
export=OUT/'pipeline_result.stl'
class Dialog(QFileDialog):
    def exec(self):return 1
    def selectedFiles(self):return [str(export)]
with patch('editor_base_1208.QFileDialog',Dialog):w.save_mesh(True)
read=g.read_mesh(export);assert read.is_volume and np.isclose(read.volume,w.result.volume)
w.send_to_slicer();shot('ui_05_slice')
w.generate_support();w.cancel_support()
try:w.future.result(timeout=90)
except RuntimeError:pass
w.poll_support();assert not w.layers and w._slice_state=='cancelled'
records['cancel_requested_and_discarded']=True
w.generate_support();w.future.result(timeout=90);w.poll_support()
assert len(w.layers)==27 and w.layer_ends[-1]==6325
w.tabs.setCurrentWidget(w.playback_panel);w.seek_layer(13);w.toggle_playback();assert w.play_timer.isActive();w.pause_print();shot('ui_06_preview')
records['pipeline']=dict(layers=len(w.layers),segments=w.layer_ends[-1],volume=float(read.volume),play_pause=True)
# Real stale-state screenshot: changing editor geometry must remove every old path.
w.tabs.setCurrentWidget(w.edit_panel);w.fields['translation'][0].setValue(3)
assert not w.layers and w.editor_slice_stale();w.tabs.setCurrentWidget(w.settings_panel);shot('ui_stale_slice')
w.generate_support();assert w.future is None
w.load_image(ROOT/'1117/mount_rainier_depth.png');w.mode.setCurrentIndex(1);shot('ui_07_relief_pending')
w.generate_relief();w.relief_future.result(timeout=90);w.finish_relief();w.tabs.setCurrentWidget(w.relief_panel);shot('ui_08_relief_generated')
assert w.mapper.GetInput().GetNumberOfPolys()==159996
records['relief']=dict(faces=159996,ambient=w.actor.GetProperty().GetAmbient(),lights=[x.GetIntensity() for x in w.viewport_style.lights])
# Recent project: save a real project into evidence directory and show the real menu.
w.tabs.setCurrentWidget(w.edit_panel)
path=OUT/'session_example.meshwork'
with patch('experience_1208.QFileDialog.getSaveFileName',return_value=(str(path),'')):assert w.save_project(True)
w.experience.refresh_recent();menu=w.experience.recent_menu;menu.show();QTest.qWait(100);menu.grab().save(str(after/'ui_recent_menu.png'));menu.hide()
(OUT/'actual_run.json').write_text(json.dumps(records,indent=2,ensure_ascii=False),encoding='utf-8')
w.close();print(json.dumps(records,ensure_ascii=False),flush=True)
