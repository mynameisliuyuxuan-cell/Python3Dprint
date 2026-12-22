"""End-to-end GUI regression: same shell and source coordinates throughout the workflow."""
import sys, time, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
import trimesh
from PyQt6.QtCore import QSettings
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_editor_1208 import ModelEditor

APP = QApplication.instance() or QApplication([])


def finish(page):
    end = time.monotonic() + 90
    while page.job is not None and time.monotonic() < end:
        QTest.qWait(40)
    QTest.qWait(260)
    if page.job is not None:
        raise AssertionError('timeout: ' + page.status.text())


class UnifiedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        settings=QSettings(str(Path(self.tmp.name)/'prefs.ini'),QSettings.Format.IniFormat)
        self.w = ModelEditor(settings=settings)
        self.w._skip_discard_prompt=True
        self.w.auto_preview.setChecked(False)
        self.w.resize(1440,900)
        self.w.show()
        self.w.viewport.Initialize()
        self.addCleanup(self.close)
    def close(self):
        for lab in self.w.workspace.pages.values():
            finish(lab)
        self.w.close()
    def test_one_window_persistent_modes(self):
        w=self.w
        g=w.open_porous(True); finish(g)
        self.assertIs(g.window(), w)
        self.assertIsNone(APP.activeModalWidget())
        self.assertFalse(w.experience.dock.isVisible())
        g.pitch.setValue(g.pitch.value()+1)
        pitch=g.pitch.value()
        w.workspace.nav.setCurrentIndex(1)
        p=w.workspace.pages[1]; finish(p)
        self.assertFalse(g.isVisible()); self.assertIs(p.window(), w)
        self.assertIs(w.open_porous(True),g); self.assertEqual(g.pitch.value(),pitch)
        self.assertFalse(g.valid)
        w.workspace.nav.setCurrentIndex(0); self.assertTrue(w.viewport.isVisible()); self.assertTrue(w.experience.dock.isVisible())
        w.new_project()
        self.assertFalse(w.workspace.pages)

    def test_world_snapshot_to_closed_result_and_slicer(self):
        w=self.w
        src=trimesh.creation.box([32,24,20]);src.apply_translation([47,-25,29])
        w.set_source('A',src,'偏移盒'); original=w.current_world('A').bounds.mean(axis=0)
        g=w.open_porous(True);finish(g)
        source,take,target,send=g.bridge
        g.n.setValue(48)
        take.click(); finish(g)
        self.assertEqual(type(g.file).__name__, 'WorkspaceMesh')
        self.assertTrue(g.valid,g.status.text());self.assertTrue(send.isEnabled(),g.hint.text())
        self.assertTrue(g.rows[-1].is_volume)
        self.assertFalse(np.shares_memory(g.file.mesh.vertices, src.vertices))
        target.setCurrentIndex(2);send.click()
        self.assertEqual(w.workspace.active,0)
        self.assertIs(w.tabs.currentWidget(),w.settings_panel)
        box=np.asarray(w.mapper.GetInput().GetBounds()).reshape(3,2)
        np.testing.assert_allclose(box.mean(axis=1),original,atol=.75)
        # An edit outside the lab invalidates the input snapshot, including a hidden page.
        w.set_source('A',trimesh.creation.box([19,12,16]),'新外形')
        g=w.open_porous(True);QTest.qWait(400)
        self.assertFalse(g.bridge[-1].isEnabled(),g.hint.text())
        self.assertIn('重新读取',g.hint.text())

    def test_recomputed_result_has_distinct_revision(self):
        w=self.w; w.auto_preview.setChecked(False)
        w.set_source('A',trimesh.creation.box([32,24,20]),'A')
        w.set_source('B',trimesh.creation.box([48,48,48]),'B')
        w.operation.setCurrentIndex(w.operation.findData('intersection'))
        w.run_boolean(); w.edit_future.result(timeout=45); w.finish_job()
        g=w.open_porous(True); finish(g)
        source,take,target,send=g.bridge
        g.n.setValue(48); source.setCurrentIndex(2); take.click(); finish(g)
        self.assertTrue(send.isEnabled(),g.hint.text())
        w.workspace.activate(0)
        original_revision=w.revision
        w.run_boolean(); w.edit_future.result(timeout=45); w.finish_job()
        self.assertEqual(w.revision,original_revision)
        w.workspace.activate(2); QTest.qWait(350)
        self.assertFalse(send.isEnabled(),g.hint.text())

    def test_periodic_source_to_object_preserves_source(self):
        w=self.w
        src=trimesh.creation.box([28,24,20]);w.set_source('A',src,'原件')
        p=w.open_porous(False);finish(p)
        source,take,target,send=p.bridge
        p.res.setValue(48);take.click();finish(p)
        self.assertTrue(send.isEnabled(),p.hint.text())
        self.assertEqual(type(p.path).__name__,'WorkspaceMesh')
        target.setCurrentIndex(1);send.click()
        self.assertEqual(w.workspace.active,0);self.assertEqual(w.names['A'],'原件')
        self.assertTrue(w.sources['B'].is_volume)
        self.assertLess(w.sources['B'].volume,w.sources['A'].volume)
        self.assertIs(p,w.open_porous(False))

if __name__=='__main__':
    unittest.main(verbosity=2)
