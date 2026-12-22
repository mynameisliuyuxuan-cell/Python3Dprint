"""Integration tests for protection of existing inputs and stale lab geometry."""
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import trimesh
from PyQt6.QtCore import QSettings
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox, QToolButton

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_editor_1208 import ModelEditor

APP = QApplication.instance() or QApplication([])


class PorousTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        prefs = QSettings(str(Path(tmp.name)/'prefs.ini'), QSettings.Format.IniFormat)
        w = self.w = ModelEditor(settings=prefs)
        w._skip_discard_prompt = True
        self.addCleanup(w.close)
        w.show()
        w.viewport.Initialize()
        w.auto_preview.setChecked(False)

    def test_menu_routes(self):
        button = next(b for b in self.w.findChildren(QToolButton) if b.text()=='多孔结构')
        with patch.object(self.w, 'open_porous') as launch:
            for i, action in enumerate(button.menu().actions()):
                action.trigger()
                launch.assert_called_with(i)
            self.assertEqual(launch.call_count, 2)

    def test_replace_and_invalidation(self):
        w = self.w
        w.set_source('A', trimesh.creation.box([32,24,20]), '原件')
        lab = w.open_porous(True)
        self.addCleanup(lambda: lab.close() if APP.activeModalWidget() is lab else None)
        deadline = time.monotonic()+60
        while lab.job and time.monotonic()<deadline:
            QTest.qWait(80)
        QTest.qWait(350)
        source, take, target, send = lab.bridge
        target.setCurrentIndex(0)
        self.assertTrue(send.isEnabled(), lab.status.text())
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No) as confirm:
            send.click()
            confirm.assert_called_once()
        self.assertEqual(w.names['A'], '原件')
        self.assertTrue(lab.isVisible())
        lab.pitch.setValue(lab.pitch.value()+1)
        QTest.qWait(300)
        self.assertFalse(send.isEnabled())
        self.assertEqual(w.sources['A'].volume, 32*24*20)
        lab.close()
