"""P4 regression tests use temporary INI preferences and files only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from concurrent.futures import Future
from threading import Event
import hashlib,sys,unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QApplication,QMessageBox
from model_editor_1208 import ModelEditor
from experience_1208 import LIBRARY,RecentProjects,ExampleLibrary
import mesh_tools_1208 as g
APP=QApplication.instance() or QApplication([])

class ExperienceTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.root=Path(self.temp.name)
        self.settings=QSettings(str(self.root/'prefs.ini'),QSettings.Format.IniFormat)
        self.w=ModelEditor(settings=self.settings);self.w._skip_discard_prompt=True
    def tearDown(self):self.w.close();self.temp.cleanup()
    def plate(self):
        self.w.mount_demo();self.w.edit_future.result(timeout=30);self.w.finish_job();self.w.auto_preview.setChecked(False)
    def project(self):
        self.plate();path=self.root/'saved.meshwork'
        with patch('experience_1208.QFileDialog.getSaveFileName',return_value=(str(path),'')):
            self.assertTrue(self.w.save_project())
        return path
    def test_six_templates_and_original_protection(self):
        paths=list(LIBRARY.glob('*/*.meshwork'));self.assertEqual(len(paths),6)
        hashes={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        for path in paths:
            self.assertTrue(self.w.open_test_model(path));self.assertIsNone(self.w.project_path)
            self.assertIsNotNone(self.w.sources['A']);self.assertFalse(self.w.dirty)
            self.w.fields['translation'][0].setValue(2)
            with patch('experience_1208.QFileDialog.getSaveFileName',return_value=(str(path),'')),patch('experience_1208.QMessageBox.warning') as warn:
                self.assertFalse(self.w.save_project());warn.assert_called_once()
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),hashes[path])
        self.assertEqual(self.w.experience.recent.paths(),[])
    def test_template_save_as_user_project(self):
        path=next(LIBRARY.glob('01*/*.meshwork'));self.w.open_test_model(path)
        target=self.root/'my_bracket.meshwork'
        with patch('experience_1208.QFileDialog.getSaveFileName',return_value=(str(target),'')):
            self.assertTrue(self.w.save_project())
        self.assertEqual(self.w.project_path,target);self.assertTrue(target.is_file())
        self.assertIn(str(target),self.w.experience.recent.paths())
    def test_recent_limit_order_dedup_clear(self):
        recent=RecentProjects(self.settings)
        for i in range(12):recent.add(self.root/f'{i}.meshwork')
        recent.add(self.root/'6.meshwork')
        self.assertEqual(len(recent.paths()),10);self.assertEqual(recent.paths()[0],str(self.root/'6.meshwork'))
        self.assertEqual(len(set(recent.paths())),10);recent.clear();self.assertEqual(recent.paths(),[])
    def test_missing_recent_is_reported_and_removed(self):
        path=self.root/'missing.meshwork';self.w.experience.recent.add(path)
        with patch('experience_1208.QMessageBox.warning') as warn:self.assertFalse(self.w.open_recent(path));warn.assert_called_once()
        self.assertEqual(self.w.experience.recent.paths(),[]);self.assertIsNone(self.w.sources['A'])
    def test_recent_open_and_unsaved_cancel(self):
        path=self.project();self.w.fields['translation'][0].setValue(13)
        self.w._skip_discard_prompt=False;revision=self.w.revision
        with patch('workbench_1208.QMessageBox.question',return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(self.w.open_recent(path));self.assertFalse(self.w.open_test_model(next(LIBRARY.glob('02*/*.meshwork'))))
            self.w.new_project()
        self.assertEqual(self.w.revision,revision);self.assertTrue(self.w.dirty)
        self.w._skip_discard_prompt=True;self.assertTrue(self.w.open_recent(path));self.assertFalse(self.w.dirty)
    def test_unsaved_save_cancel_prevents_navigation(self):
        self.plate();self.w._skip_discard_prompt=False
        with patch('workbench_1208.QMessageBox.question',return_value=QMessageBox.StandardButton.Save),patch('experience_1208.QFileDialog.getSaveFileName',return_value=('','')):
            self.assertFalse(self.w.open_test_model(next(LIBRARY.glob('02*/*.meshwork'))))
        self.assertIsNotNone(self.w.result);self.w._skip_discard_prompt=True
    def test_settings_restore_preferences_only(self):
        self.plate();self.w.resize(1100,760);self.w.inspector.setCurrentIndex(2)
        self.w.model_overlay.setChecked(False);self.w.path_toggles['solid'].setChecked(False)
        self.w.experience.remember_directory(self.root/'test.stl');self.w.experience.save_preferences()
        other=ModelEditor(settings=self.settings)
        try:
            self.assertEqual(other.inspector.currentIndex(),2);self.assertFalse(other.model_overlay.isChecked())
            self.assertFalse(other.path_toggles['solid'].isChecked());self.assertEqual(other.experience.directory(),str(self.root))
            self.assertIsNone(other.result);self.assertTrue(all(m is None for m in other.sources.values()));self.assertEqual(other.layers,[])
        finally:other.close()
    def test_offscreen_window_is_clamped(self):
        self.w.move(40000,40000);self.settings.setValue('window/geometry',self.w.saveGeometry())
        other=ModelEditor(settings=self.settings)
        try:
            rect=QGuiApplication.primaryScreen().availableGeometry()
            self.assertTrue(rect.contains(other.frameGeometry()),(rect,other.frameGeometry()))
        finally:other.close()
    def test_modified_geometry_discards_paths_and_blocks_slice(self):
        self.plate();self.w.send_to_slicer()
        self.w.layers=[(.3,12)];self.w.layer_ends=[12]
        self.w.fields['translation'][0].setValue(4)
        self.assertTrue(self.w.editor_slice_stale());self.assertEqual(self.w.layers,[])
        self.w.generate_support();self.assertIsNone(self.w.future)
        self.assertIn('切片模型需要更新',self.w.experience.status_text())
        self.w.send_to_slicer();self.assertFalse(self.w.editor_slice_stale())
    def test_recomputed_result_invalidates_same_revision_slice(self):
        self.plate();self.w.send_to_slicer();revision=self.w.revision
        self.w.run_boolean();self.w.edit_future.result(timeout=30);self.w.finish_job()
        self.assertEqual(self.w.revision,revision);self.assertTrue(self.w.editor_slice_stale())
    def test_late_slice_is_discarded(self):
        self.plate();self.w.send_to_slicer();self.w.future=Future();self.w.cancel_event=Event()
        self.w._slice_task_epoch=self.w._slice_epoch
        self.w.invalidate_support();self.w.future.set_result({'layers':[(.3,8)]})
        self.w.poll_support();self.assertEqual(self.w.layers,[]);self.assertEqual(self.w._slice_state,'cancelled')
    def test_cancel_geometry_does_not_apply_result(self):
        self.plate();self.w.result=None;self.w.edit_future=Future();self.w.cancel_edit();self.w.finish_job()
        self.assertIsNone(self.w.edit_future);self.assertIsNone(self.w.result);self.assertIn('已取消',self.w.result_info.text())
    def test_open_mesh_volume_is_not_claimed(self):
        import trimesh
        mesh=trimesh.creation.box();mesh.update_faces(np.arange(len(mesh.faces)-1))
        self.w.set_source('A',mesh,'open.stl');text=self.w.experience.model_text()
        self.assertIn('非封闭',text);self.assertIn('体积不适用',text);self.assertNotIn('mm³',text)
    def test_slice_failure_has_real_error_state(self):
        self.plate();self.w.send_to_slicer();self.w.future=Future();self.w.cancel_event=Event()
        self.w._slice_task_epoch=self.w._slice_epoch;self.w.future.set_exception(RuntimeError('expected test failure'))
        with patch('experience_1208.QMessageBox.warning') as warn:self.w.poll_support();warn.assert_called_once()
        self.assertEqual(self.w._slice_state,'error');self.assertIn('切片失败',self.w.experience.status_text())
    def test_custom_color_and_corrupt_recent_preferences(self):
        self.settings.setValue('recent/projects',42)
        self.assertEqual(RecentProjects(self.settings).paths(),[])
        self.w.actor.GetProperty().SetColor(.2,.3,.4);self.w.experience.save_preferences()
        other=ModelEditor(settings=self.settings)
        try:self.assertTrue(np.allclose(other.actor.GetProperty().GetColor(),(.2,.3,.4)))
        finally:other.close()
    def test_new_project_clears_slice_source(self):
        self.plate();self.w.send_to_slicer();self.w.layers=[(.3,3)];self.w.layer_ends=[3]
        self.w.new_project();self.assertIsNone(self.w.current_path);self.assertEqual(self.w.layers,[])
        self.assertIsNone(self.w.result);self.assertFalse(self.w.editor_slice_stale())

if __name__=='__main__':unittest.main(verbosity=2)
