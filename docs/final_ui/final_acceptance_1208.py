from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
import sys,json
sys.path.insert(0,r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint\1208')
from PyQt6.QtWidgets import QApplication,QFileDialog
from model_editor_1208 import ModelEditor
import mesh_tools_1208 as geometry
app=QApplication([]);w=ModelEditor();w._skip_discard_prompt=True
root=Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint')
records=[]
def record(name,**data):
    records.append(dict(test=name,**data));print(name,data,flush=True)
try:
    with TemporaryDirectory() as temp:
        output=Path(temp)/'验收浮雕.stl'
        class SaveDialog(QFileDialog):
            def exec(self):return 1
            def selectedFiles(self):return [str(output)]
        for mode,filename in ((1,'face_depth.png'),(0,'face.jpg')):
            start=perf_counter()
            w.load_image(root/'0929'/filename);w.mode.setCurrentIndex(mode)
            w.width.setValue(65);w.rise.setValue(6);w.base.setValue(2)
            w.generate_relief();w.relief_future.result(timeout=180);w.finish_relief()
            assert w.tabs.currentWidget() is w.settings_panel
            assert w.mapper.GetInput().GetNumberOfPolys()>0
            with patch('image_relief_viewer.QFileDialog',SaveDialog):w.export_stl()
            mesh=geometry.read_mesh(output)
            assert mesh.is_volume and mesh.is_watertight
            assert abs(mesh.extents[0]-65)<.01
            assert abs(mesh.extents[2]-8)<.01
            w.color_mode.setCurrentText('地形渐变');assert w.mapper.GetScalarVisibility()
            w.color_mode.setCurrentText('单色');assert not w.mapper.GetScalarVisibility()
            record('heightmap' if mode else 'photo_depth',triangles=len(mesh.faces),closed=True,seconds=round(perf_counter()-start,2))
        # Slice the actually generated photo relief, not a replacement fixture.
        w.generate_support();w.future.result(timeout=180);w.poll_support()
        assert w.layers and w.layer_ends[-1]>0
        w.tabs.setCurrentWidget(w.playback_panel)
        w.seek_layer(min(3,len(w.layers)));assert w.active_layer==min(3,len(w.layers))
        w.toggle_playback();assert w.play_timer.isActive();w.pause_print();assert not w.play_timer.isActive()
        w.layer_mode.setCurrentIndex(1);w.seek_layer(2);assert w.active_layer==2
        w.show_model();assert w.tabs.currentWidget() is w.settings_panel
        record('photo_relief_actual_slice',layers=len(w.layers),segments=w.layer_ends[-1],play_pause_seek_return=True)
        sample=next((root/'1208'/'samples'/'实用测试模型').glob('02*/*.meshwork'))
        w.load_project(sample);w.run_boolean();w.edit_future.result(timeout=30);w.finish_job()
        assert w.result.is_volume
        w.result_to_a();assert w.sources['B'] is None
        w.undo();assert w.sources['B'] is not None
        w.redo();assert w.sources['B'] is None
        record('shell_project_boolean_apply_undo_redo',passed=True)
finally:
    w.close()
    Path('final_acceptance_results.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
