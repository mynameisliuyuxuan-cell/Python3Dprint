from pathlib import Path
import sys, json, time, hashlib, subprocess
import numpy as np
ROOT=Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint');sys.path.insert(0,str(ROOT/'1208'))
side=sys.argv[1];out=ROOT/'docs/release_v1/P3'/side
if side=='before':
    import viewport_style_1208
    viewport_style_1208.install=lambda w:None  # exactly skip the P3 presentation install
from model_editor_1208 import ModelEditor
from PyQt6.QtWidgets import QApplication,QFileDialog
from PyQt6.QtCore import QPoint,QRect,Qt
from PyQt6.QtTest import QTest
from PyQt6.QtGui import QImage,QPainter
from unittest.mock import patch
import vtk
from vtk.util.numpy_support import vtk_to_numpy
import mesh_tools_1208 as g
app=QApplication([]);w=ModelEditor();w._skip_discard_prompt=True;w.show();w.viewport.Initialize();QTest.qWait(100)
records={}
def digest(mesh):return hashlib.sha256(mesh.vertices.tobytes()+mesh.faces.tobytes()).hexdigest()
def shot(name):
    QTest.qWait(300);app.processEvents();w.render_window.Render()
    rd=vtk.vtkWindowToImageFilter();rd.SetInput(w.render_window);rd.ReadFrontBufferOff();rd.Update()
    x,y,_=rd.GetOutput().GetDimensions();pixels=np.flipud(vtk_to_numpy(rd.GetOutput().GetPointData().GetScalars()).reshape(y,x,-1)).copy()
    image=QImage(pixels.data,x,y,pixels.strides[0],QImage.Format.Format_RGB888).copy()
    camera=w.renderer.GetActiveCamera()
    records.setdefault('screens',{})[name]=dict(viewport=list(w.render_window.GetSize()),window=[w.size().width(),w.size().height()],camera=dict(position=camera.GetPosition(),focal=camera.GetFocalPoint(),up=camera.GetViewUp(),scale=camera.GetParallelScale(),parallel=camera.GetParallelProjection()))
    window=w.grab();p=QPainter(window);p.drawImage(QRect(w.viewport.mapTo(w,QPoint()),w.viewport.size()),image);p.end();window.save(str(out/('ui_'+name+'.png')))
shot('01_empty')
w.mount_demo();w.edit_future.result(timeout=30);w.finish_job();w.auto_preview.setChecked(False)
for i,name in enumerate(('02_transform','03_boolean','04_array')):
    w.inspector.setCurrentIndex(i);shot(name)
original={k:digest(m) for k,m in w.world.items() if m is not None};original['result']=digest(w.result)
# Four standard camera views, wire cutter, selected bounding outline, and real cell picking.
w.inspector.setCurrentIndex(1);w.view_mode.setCurrentIndex(1)
pick=[]
for index in range(4):
    w.product_ui.change_camera(index);w.render_window.Render()
    picker=vtk.vtkCellPicker();picker.SetTolerance(.005);picker.PickFromListOn();picker.AddPickList(w.edit_actors['A'])
    n=picker.Pick(w.render_window.GetSize()[0]/2,w.render_window.GetSize()[1]/2,0,w.renderer)
    # Center lies in the plate's hole; test at projected physical material point.
    w.renderer.SetWorldPoint(15,0,4,1);w.renderer.WorldToDisplay();p=w.renderer.GetDisplayPoint()
    n=picker.Pick(p[0],p[1],0,w.renderer)
    assert n and picker.GetActor()==w.edit_actors['A'],(index,p)
    assert w.edit_actors['B'].GetProperty().GetRepresentation()==vtk.VTK_WIREFRAME
    assert w.selection_actor.GetVisibility()
    pick.append(dict(view=index,picked=True));shot('view_'+str(index))
w.frame_editor();w.view_mode.setCurrentIndex(2)
assert all(digest(w.world[k])==v for k,v in original.items() if k!='result') and digest(w.result)==original['result']
records['navigation_picking']=pick
# Real software export method and readback, not an alternative export implementation.
export=out/'pipeline_export.stl'
class Dialog(QFileDialog):
    def exec(self):return 1
    def selectedFiles(self):return [str(export)]
with patch('editor_base_1208.QFileDialog',Dialog):w.save_mesh(True)
mesh=g.read_mesh(export);assert mesh.is_volume
assert np.allclose(mesh.bounds,w.result.bounds) and np.isclose(mesh.volume,w.result.volume)
w.send_to_slicer();shot('05_slice_settings')
w.generate_support();w.future.result(timeout=90);w.poll_support()
assert len(w.layers)==27 and w.layer_ends[-1]==6325
w.tabs.setCurrentWidget(w.playback_panel);w.seek_layer(13);w.toggle_playback();assert w.play_timer.isActive();w.pause_print()
if side=='after':w.viewport_style.sync_details()
shot('06_print_preview')
records['pipeline']=dict(layers=len(w.layers),segments=w.layer_ends[-1],play_pause=True,export_volume=float(mesh.volume))
# Inspect relief through the actual inherited actor, independently of editing actors.
w.load_image(ROOT/'1117/mount_rainier_depth.png');w.mode.setCurrentIndex(1)
if side=='after':w.viewport_style.sync_details();assert w.viewport_style.relief_notice.isVisible()
shot('07_image_pending')
# No DPT download or inference: use local grayscale height-map mode.
w.generate_relief();w.relief_future.result(timeout=90)
w.finish_relief();app.processEvents()
if side=='after':w.viewport_style.sync_details();assert not w.viewport_style.relief_notice.isVisible()
shot('08_relief_generated')
records['relief_polys']=w.mapper.GetInput().GetNumberOfPolys()
# Interactive camera rotation: 40 frames, wait for the GPU; fixed model and camera.
w.tabs.setCurrentWidget(w.edit_panel);w.view_mode.setCurrentIndex(2);w.frame_editor()
measure=[]
for i in range(45):
    w.renderer.GetActiveCamera().Azimuth(2);w.renderer.ResetCameraClippingRange()
    start=time.perf_counter();w.render_window.Render();w.render_window.WaitForCompletion()
    if i>=5:measure.append((time.perf_counter()-start)*1000)
records['orbit']=dict(frames_ms=measure,median_ms=float(np.median(measure)),p95_ms=float(np.percentile(measure,95)))
try:
    records['gpu_snapshot']=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used,memory.total','--format=csv,noheader'],text=True).strip()
    records['process_memory']=subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,used_gpu_memory','--format=csv,noheader'],text=True).strip()
except (FileNotFoundError,subprocess.CalledProcessError) as exc:records['gpu_snapshot']=str(exc)
records['vtk']=vtk.vtkVersion.GetVTKVersion()
(out/'interaction.json').write_text(json.dumps(records,indent=2),encoding='utf-8');print(json.dumps(records,ensure_ascii=False),flush=True)
w.close()

