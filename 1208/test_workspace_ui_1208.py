"""Regression coverage for relief color access and workspace-specific shortcuts."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys,unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from PyQt6.QtCore import QSettings,QPoint,Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication,QToolBar
from PyQt6.QtTest import QTest
from model_editor_1208 import ModelEditor
from image_relief import make_relief
APP=QApplication.instance() or QApplication([])
class WorkspaceUITests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.w=ModelEditor(settings=QSettings(str(Path(self.temp.name)/'prefs.ini'),QSettings.Format.IniFormat))
        self.w._skip_discard_prompt=True;self.w.show();self.w.viewport.Initialize();QTest.qWait(120)
    def tearDown(self):self.w.close();self.temp.cleanup()
    def test_color_access_stays_in_relief_and_updates_real_mapper(self):
        w=self.w;mesh=make_relief(np.tile(np.arange(32,dtype=np.uint8),(32,1)),False,50,8,2,False)
        w.display_mesh(mesh,Path(self.temp.name)/'height.png');w.tabs.setCurrentWidget(w.relief_panel)
        self.assertTrue(w.model_color_controls.isVisible());self.assertTrue(w.model_color_controls.isAncestorOf(w.color_mode))
        self.assertEqual([w.color_mode.itemText(i) for i in range(w.color_mode.count())],['单色','地形渐变','蓝橙渐变'])
        for palette in ('地形渐变','蓝橙渐变'):
            w.color_mode.setCurrentText(palette)
            self.assertTrue(w.mapper.GetScalarVisibility());self.assertIs(w.tabs.currentWidget(),w.relief_panel)
            self.assertNotEqual(w.color_scale.GetColor(w.actor.GetBounds()[4]),w.color_scale.GetColor(w.actor.GetBounds()[5]))
        w.color_mode.setCurrentIndex(0);QTest.qWait(200)
        with patch('image_relief_viewer.QColorDialog.getColor',return_value=QColor('#547f99')):
            QTest.mouseClick(w.model_color_button,Qt.MouseButton.LeftButton)
        self.assertIs(w.tabs.currentWidget(),w.relief_panel)
        self.assertTrue(np.allclose(w.actor.GetProperty().GetColor(),QColor('#547f99').getRgbF()[:3]))
    def test_color_controls_visible_at_small_window_and_shared_with_settings(self):
        w=self.w
        for width,height in ((1024,720),(1280,860)):
            w.resize(width,height)
            for page in (w.relief_panel,w.settings_panel):
                w.tabs.setCurrentWidget(page);QTest.qWait(80)
                self.assertTrue(w.color_mode.isVisible());self.assertTrue(w.model_color_button.isVisible())
                p=w.model_color_controls.mapTo(w,QPoint())
                self.assertGreaterEqual(p.x(),0);self.assertGreaterEqual(p.y(),0)
                self.assertLessEqual(p.x()+w.model_color_controls.size().width(),w.size().width())
                self.assertLessEqual(p.y()+w.model_color_controls.size().height(),w.size().height())
    def test_left_model_shortcuts_do_not_leave_nonediting_workspace(self):
        w=self.w;bar=next(b for b in w.findChildren(QToolBar) if b.windowTitle()=='常用工具')
        actions={a.text():a for a in bar.actions() if a.text()}
        for page in (w.relief_panel,w.settings_panel,w.playback_panel):
            w.tabs.setCurrentWidget(page)
            for name in ('移','转','缩','阵','撤销','重做'):
                self.assertFalse(actions[name].isEnabled());actions[name].trigger()
                self.assertIs(w.tabs.currentWidget(),page)
        w.tabs.setCurrentWidget(w.edit_panel)
        for name in ('移','转','缩','阵'):self.assertTrue(actions[name].isEnabled())
        actions['阵'].trigger();self.assertIs(w.tabs.currentWidget(),w.edit_panel);self.assertEqual(w.inspector.currentIndex(),2)
if __name__=='__main__':unittest.main(verbosity=2)
