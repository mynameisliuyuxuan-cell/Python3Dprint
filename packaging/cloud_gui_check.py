"""Run the unmodified app entry or unittest using real EGL on headless Linux only.

QVTK's normal Qt binding passes winId() to SetWindowInfo(). With Qt 'offscreen'
that ID is a placeholder, not a native window: don't attach EGL to that ID.
All actors, calculations, transfers, OpenGL rendering and QApplication remain real.
Usage: python packaging/cloud_gui_check.py main.py --acceptance-dir OUT --no-prusa
       python packaging/cloud_gui_check.py unittest discover -s 1208 -p 'test_*.py' -v
"""
import os, sys, runpy
from pathlib import Path
if sys.platform != 'linux' or not os.environ.get('QT_QPA_PLATFORM','').startswith('offscreen'):
    raise SystemExit("Only for an explicitly configured offscreen Linux environment.")
os.environ.setdefault("EGL_PLATFORM","surfaceless")
os.environ.setdefault("LIBGL_ALWAYS_SOFTWARE","1")
import vtk
from vtkmodules.qt import QVTKRenderWindowInteractor as bridge

class OffscreenWindow(vtk.vtkEGLRenderWindow):
    def __init__(self):
        super().__init__()
        self.SetOffScreenRendering(1)
    def SetWindowInfo(self, placeholder):
        # No physical window exists in Qt's offscreen platform.
        return

bridge.vtkRenderWindow=OffscreenWindow
entry=sys.argv.pop(1)
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
if entry=="main.py":
    runpy.run_path(str(root / entry),run_name="__main__")
elif entry=="layout":
    runpy.run_path(str(root / "packaging/workspace_layout_qa.py"),run_name="__main__")
elif entry=="unittest":
    try:
        runpy.run_module("unittest",run_name="__main__")
    finally:
        # Qt test modules hold one global QApplication, and closed (hidden)
        # top-level widgets can outlive the interpreter's VTK extension state.
        # Release those native objects while both Python and the Qt loop exist.
        from PyQt6 import sip
        from PyQt6.QtCore import QCoreApplication, QEvent
        from PyQt6.QtWidgets import QApplication
        import gc
        app=QApplication.instance()
        if app is not None:
            QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
            for widget in app.topLevelWidgets():
                if not sip.isdeleted(widget):
                    sip.delete(widget)
            gc.collect()
else:
    raise SystemExit("Expected main.py or unittest.")
