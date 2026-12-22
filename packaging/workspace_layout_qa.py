"""Interactive layout checks and actual renderer capture at logical window sizes.

Run (Windows native): python packaging/workspace_layout_qa.py OUTPUT [WIDTHxHEIGHT ...]
Headless: python packaging/cloud_gui_check.py layout OUTPUT 1440x900 1280x720
Use a separate process with QT_SCALE_FACTOR=1.25 to exercise HiDPI.
"""
import sys,os,json,time
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from PyQt6 import sip
from PyQt6.QtCore import QSettings,Qt,QPoint,QRect
from PyQt6.QtGui import QImage,QPainter
from PyQt6.QtWidgets import QApplication,QScrollArea
from PyQt6.QtTest import QTest
import vtk
from vtk.util.numpy_support import vtk_to_numpy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'1208'))
from model_editor_1208 import ModelEditor
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
sizes=[tuple(map(int,s.lower().split('x'))) for s in sys.argv[2:]] or [(1440,900),(1280,720)]
app=QApplication([]);tmp=TemporaryDirectory()
w=ModelEditor(settings=QSettings(str(Path(tmp.name)/'prefs.ini'),QSettings.Format.IniFormat))
w._skip_discard_prompt=True;w.show();w.viewport.Initialize();QTest.qWait(250)
def ready(page):
    t=time.monotonic()+90
    while page.job is not None and time.monotonic()<t:QTest.qWait(60)
    QTest.qWait(330)
    assert page.job is None and page.valid,page.status.text()
def visible(widget):
    r=QRect(widget.mapTo(w,QPoint()),widget.size())
    return widget.isVisibleTo(w) and w.rect().contains(r) and all(a.contentsRect().contains(widget.mapTo(a,widget.rect().center())) for a in ancestors(widget))
def ancestors(widget):
    p=widget.parentWidget()
    while p is not None and p is not w:
        yield p
        p=p.parentWidget()
def capture(page,name):
    view=page.view;rw=view.GetRenderWindow();rw.Render()
    f=vtk.vtkWindowToImageFilter();f.SetInput(rw);f.ReadFrontBufferOff();f.Update()
    x,y,_=f.GetOutput().GetDimensions();pix=np.flipud(vtk_to_numpy(f.GetOutput().GetPointData().GetScalars()).reshape(y,x,-1)).copy()
    if not (pix.shape[2]==3 and pix.std()>8):raise AssertionError('3D render missing')
    shot=w.grab();p=QPainter(shot)
    p.drawImage(QRect(view.mapTo(w,QPoint()),view.size()),QImage(pix.data,x,y,pix.strides[0],QImage.Format.Format_RGB888))
    p.end();assert shot.save(str(out/name))
records=[]
try:
    for width,height in sizes:
        w.resize(width,height);QTest.qWait(200)
        for i,name in ((1,'周期'),(2,'梯度')):
            nav=w.workspace.nav
            QTest.mouseClick(nav,Qt.MouseButton.LeftButton,pos=nav.tabRect(i).center());QTest.qWait(250)
            assert w.workspace.active==i,(w.workspace.active,i)
            p=w.workspace.pages[i];ready(p)
            nav.setFocus();QTest.keyClick(nav,Qt.Key.Key_1,Qt.KeyboardModifier.AltModifier);QTest.qWait(120)
            assert w.workspace.active==0,'Alt+1 failed'
            w.workspace.nav.setFocus()
            QTest.keyClick(w.workspace.nav,Qt.Key.Key_2 if i==1 else Qt.Key.Key_3,Qt.KeyboardModifier.AltModifier)
            QTest.qWait(150);assert w.workspace.active==i,'mode shortcut failed'
            parameter=p.res if i==1 else p.pitch
            before=parameter.value();source,take,target,send=p.bridge
            primary=p.run if i==1 else p.go
            states={k:visible(v) for k,v in {'source':source,'read':take,'destination':target,'return':send,'generate':primary}.items()}
            assert all(states.values()),(name,width,height,states)
            assert not w.experience.dock.isVisible() and not w.statusBar().isVisible()
            # Actually scroll the inspector, then check the action remains usable.
            scrolls=[x for x in p.findChildren(QScrollArea) if x.isVisible() and x.verticalScrollBar().maximum()>0]
            for sc in scrolls:
                v=sc.verticalScrollBar();v.setValue(v.maximum());QTest.qWait(40)
                assert visible(primary),(name,'primary scrolled away')
                v.setValue(v.minimum())
            assert before==parameter.value()
            assert w.size().width()<=width+4 and w.size().height()<=height+4,(w.size().width(),w.size().height())
            capture(p,f'{width}x{height}-{name}.png')
            records.append(dict(mode=name,logical=[w.size().width(),w.size().height()],dpr=w.devicePixelRatioF(),viewport=[p.view.size().width(),p.view.size().height()],controls=states,scrollable=len(scrolls)))
finally:
    for page in w.workspace.pages.values():
        if page.job is not None:ready(page)
    w.close();sip.delete(w);tmp.cleanup()
(out/'layout.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(records,ensure_ascii=False))
