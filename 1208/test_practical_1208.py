import sys
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
sys.path.insert(0,str(Path(__file__).resolve().parent))
from model_editor_1208 import ModelEditor
from numeric_field_1208 import NumberField
import mesh_tools_1208 as geometry

APP = QApplication.instance() or QApplication([])


class PracticalTests(unittest.TestCase):
    def setUp(self):
        self.w = ModelEditor()
        self.w._skip_discard_prompt = True

    def tearDown(self):
        self.w.close()

    def finish(self):
        self.w.edit_future.result(timeout=30)
        self.w.finish_job()

    def test_step_unit_and_keyboard(self):
        f = NumberField(1,0,100,'×')
        f.resize(240,36)
        f.show()
        APP.processEvents()
        f.setSingleStep(.1)
        QTest.mouseClick(f.plus,Qt.MouseButton.LeftButton)
        self.assertAlmostEqual(f.value(),1.1)
        QTest.mouseClick(f.minus,Qt.MouseButton.LeftButton)
        self.assertAlmostEqual(f.value(),1)
        f.spin.setFocus()
        QTest.keyClick(f.spin,Qt.Key.Key_Up)
        self.assertAlmostEqual(f.value(),1.1)
        f.spin.selectAll()
        QTest.keyClicks(f.spin,'12.5')
        QTest.keyClick(f.spin,Qt.Key.Key_Return)
        self.assertAlmostEqual(f.value(),12.5)
        self.assertNotIn('×',f.spin.lineEdit().text())
        self.assertEqual(f.unit_label.text(),'×')
        self.assertGreater(f.spin.lineEdit().width(),80)
        f.close()

    def test_uniform_dimension_position_undo(self):
        w = self.w
        w.demo()
        w.fields['scale'][0].setValue(2)
        np.testing.assert_allclose(w.world['A'].extents,[60,60,60])
        w.undo()
        np.testing.assert_allclose(w.world['A'].extents,[30,30,30])
        w.redo()
        np.testing.assert_allclose(w.world['A'].extents,[60,60,60])
        w.dimension_fields[0].setValue(45)
        np.testing.assert_allclose(w.world['A'].extents,[45,45,45])
        w.fields['translation'][2].setValue(0)
        self.assertAlmostEqual(w.world['A'].bounds[0,2],0)
        w.scale_link.setChecked(False)
        w.dimension_fields[0].setValue(90)
        np.testing.assert_allclose(w.world['A'].extents,[90,45,45])

    def test_cutting_and_no_coplanar_surfaces(self):
        w = self.w
        w.mount_demo()
        self.finish()
        self.assertTrue(w.result.is_volume)
        expected = 60*40*8 - 96/2 * 5**2 * np.sin(2*np.pi/96)*8
        self.assertAlmostEqual(w.result.volume,expected,places=2)
        w.view_mode.setCurrentIndex(1)
        w.update_visibility()
        self.assertEqual(w.edit_actors['A'].GetProperty().GetRepresentation(),2)
        self.assertEqual(w.edit_actors['B'].GetProperty().GetRepresentation(),1)
        self.assertEqual(w.edit_actors['A'].GetProperty().GetOpacity(),1)
        w.operands.setChecked(True)
        w.view_mode.setCurrentIndex(0)
        self.assertEqual(w.edit_actors['A'].GetProperty().GetRepresentation(),1)
        self.assertEqual(w.edit_actors['B'].GetProperty().GetRepresentation(),1)
        w.result_to_a()
        self.assertIsNone(w.sources['B'])
        self.assertAlmostEqual(w.sources['A'].volume,expected,places=2)
        w.undo()
        self.assertIsNotNone(w.sources['B'])
        self.assertIsNotNone(w.result)

    def test_project_roundtrip(self):
        w = self.w
        w.mount_demo()
        self.finish()
        w.auto_preview.setChecked(False)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'带孔零件.meshwork'
            geometry.save_project(path,w.sources,w.names,w.states,w.result,w.options())
            expected = w.result.volume
            w.remove_selected()
            w.load_project(path)
            self.assertAlmostEqual(w.result.volume,expected,places=4)
            self.assertIsNotNone(w.sources['A'])
            self.assertIsNotNone(w.sources['B'])
            self.assertEqual(w.operation.currentData(),'difference')
            self.assertFalse(w.dirty)

    def test_live_preview_and_stale_generation(self):
        w = self.w
        w.demo()
        w.operation.setCurrentIndex(0)
        w.auto_preview.setChecked(True)
        QTest.qWait(800)
        if w.edit_future is not None:
            self.finish()
        self.assertIsNotNone(w.result)
        w.run_boolean()
        w.fields['translation'][0].setValue(3)
        self.finish()
        self.assertIsNone(w.result)
        QTest.qWait(800)
        if w.edit_future is not None:
            self.finish()
        self.assertIsNotNone(w.result)

    def test_array_gap_and_alignment(self):
        w = self.w
        w.demo()
        w.align_b(False)
        np.testing.assert_allclose(w.world['A'].bounds,w.world['B'].bounds)
        w.active.setCurrentIndex(0)
        w.run_array()
        self.finish()
        np.testing.assert_allclose(w.result.extents,[65,30,30])
        self.assertEqual(len(w.result.split()),2)
        self.assertFalse(w.auto_preview.isChecked())

    def test_shared_slicer_transfer(self):
        w = self.w
        w.mount_demo()
        self.finish()
        w.send_to_slicer()
        self.assertEqual(w.tabs.currentWidget(),w.settings_panel)
        self.assertAlmostEqual(w.print_height.value(),8)
        # Geometry transfer is valid without a slicer, but generating G-code is not.
        self.assertEqual(w.generate_button.isEnabled(), w.prusa_available)

    def test_multiple_holes_workflow(self):
        w = self.w
        w.mount_demo()
        self.finish()
        w.active.setCurrentIndex(1)
        w.run_array()
        self.finish()
        self.assertEqual(w.result_target,'B')
        w.result_to_a()
        self.assertAlmostEqual(w.sources['A'].volume,19200)
        self.assertEqual(len(w.sources['B'].split()),2)
        w.align_b(False)
        w.run_boolean()
        self.finish()
        removed = 2*96/2*25*np.sin(2*np.pi/96)*8
        self.assertAlmostEqual(w.result.volume,19200-removed,places=2)
        self.assertTrue(w.result.is_volume)


if __name__=='__main__':
    unittest.main(verbosity=2)
