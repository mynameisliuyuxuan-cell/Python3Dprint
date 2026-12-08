from pathlib import Path
import sys,json,time,hashlib,subprocess,shutil
import numpy as np
ROOT=Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint');sys.path.insert(0,str(ROOT/'1208'))
from PyQt6.QtWidgets import QApplication
if sys.argv[1]=='before':
    import viewport_style_1208
    viewport_style_1208.install=lambda w:None  # reproduce P2 without changing the checkout
from model_editor_1208 import ModelEditor
import mesh_tools_1208 as g
import vtk
from vtk.util.numpy_support import vtk_to_numpy
side=sys.argv[1];out=ROOT/'docs/release_v1/P3'/side;out.mkdir(parents=True,exist_ok=True)
app=QApplication([]);w=ModelEditor();w._skip_discard_prompt=True;w.show();w.viewport.Initialize();app.processEvents()
results=[]
def capture(name,mesh):
    w.view_mode.setCurrentIndex(2);w.result=mesh;w.edit_actors['result'].GetMapper().SetInputData(g.to_vtk(mesh));w.update_visibility();w.frame_editor();app.processEvents()
    w.render_window.Render()
    baseline=(ROOT/'docs/release_v1/P3/before'/(name+'.json'))
    camera=w.renderer.GetActiveCamera()
    if side=='after':
        c=json.loads(baseline.read_text())['camera'];camera.SetPosition(*c['position']);camera.SetFocalPoint(*c['focal']);camera.SetViewUp(*c['up']);camera.SetParallelScale(c['scale']);camera.SetParallelProjection(c['parallel']);w.renderer.ResetCameraClippingRange()
    modes={}
    for mode,samples,fxaa in [('none',0,False),('FXAA',0,True),('MSAA4',4,False)]:
        w.render_window.SetMultiSamples(samples);w.renderer.SetUseFXAA(fxaa)
        for _ in range(3):w.render_window.Render()
        times=[]
        for _ in range(8):
            start=time.perf_counter();w.render_window.Render();times.append((time.perf_counter()-start)*1000)
        if name=='01_plate':
            rd=vtk.vtkWindowToImageFilter();rd.SetInput(w.render_window);rd.ReadFrontBufferOff();rd.Update()
            png=vtk.vtkPNGWriter();png.SetInputConnection(rd.GetOutputPort());png.SetFileName(str(out/('aa_'+mode+'.png')));png.Write()
        modes[mode]=dict(median_ms=float(np.median(times)),p95_ms=float(np.percentile(times,95)),requested_samples=samples)
    w.render_window.SetMultiSamples(0);w.renderer.SetUseFXAA(side=='after');w.render_window.Render()
    reader=vtk.vtkWindowToImageFilter();reader.SetInput(w.render_window);reader.ReadFrontBufferOff();reader.Update()
    writer=vtk.vtkPNGWriter();writer.SetInputConnection(reader.GetOutputPort());writer.SetFileName(str(out/(name+'.png')));writer.Write()
    path=out/(name+'.stl');g.export_stl(mesh,path);read=g.read_mesh(path)
    display=w.edit_actors['result'].GetMapper().GetInput()
    assert np.array_equal(vtk_to_numpy(display.GetPoints().GetData()),mesh.vertices)
    assert np.array_equal(vtk_to_numpy(display.GetPolys().GetConnectivityArray()).reshape(-1,3),mesh.faces)
    data=dict(display_geometry_identical=True,name=name,vertices_sha=hashlib.sha256(mesh.vertices.tobytes()).hexdigest(),faces_sha=hashlib.sha256(mesh.faces.tobytes()).hexdigest(),bounds=mesh.bounds.tolist(),volume=float(mesh.volume),faces=len(mesh.faces),export_volume=float(read.volume),export_sha=hashlib.sha256(path.read_bytes()).hexdigest(),viewport=list(w.render_window.GetSize()),camera=dict(position=camera.GetPosition(),focal=camera.GetFocalPoint(),up=camera.GetViewUp(),scale=camera.GetParallelScale(),parallel=camera.GetParallelProjection()),performance=modes)
    (out/(name+'.json')).write_text(json.dumps(data,indent=2));results.append(data);print(name,modes,flush=True)
w.mount_demo();w.edit_future.result(timeout=30);w.finish_job();w.auto_preview.setChecked(False);capture('01_plate',w.result)
for prefix,name in [('01','02_bracket'),('03','03_flange'),('02','04_shell')]:
    path=next((ROOT/'1208/samples/实用测试模型').glob(prefix+'*/*.meshwork'));w.load_project(path);capture(name,w.result)
mesh=g.read_mesh(ROOT/'1117/mount_rainier_relief.stl');capture('05_relief',mesh)
import trimesh
mesh=trimesh.creation.icosphere(subdivisions=7,radius=25);mesh.apply_translation([0,0,25]);capture('06_dense',mesh)
w.mount_demo();w.edit_future.result(timeout=30);w.finish_job();w.auto_preview.setChecked(False);w.send_to_slicer();w.generate_support();w.future.result(timeout=90);w.poll_support();w.tabs.setCurrentWidget(w.playback_panel);w.seek_layer(13);app.processEvents();w.render_window.Render()
reader=vtk.vtkWindowToImageFilter();reader.SetInput(w.render_window);reader.ReadFrontBufferOff();reader.Update();writer=vtk.vtkPNGWriter();writer.SetInputConnection(reader.GetOutputPort());writer.SetFileName(str(out/'07_paths.png'));writer.Write()
(out/'hardware.txt').write_text(w.render_window.ReportCapabilities(),encoding='utf-8')
(out/'summary.json').write_text(json.dumps(dict(vtk=vtk.vtkVersion.GetVTKVersion(),scenes=results,layers=len(w.layers),segments=w.layer_ends[-1],gpu_memory='Unavailable: no per-process VRAM query implemented; CPU mesh size is not GPU memory.'),indent=2))
w.close()
