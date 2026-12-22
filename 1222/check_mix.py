from gradient_lab import *
from PyQt6.QtTest import QTest
from tempfile import TemporaryDirectory
import time

def wait():
    start = time.monotonic()
    while w.job:
        QTest.qWait(40)
        assert time.monotonic()-start<120
    assert w.valid,w.status.text()
    QTest.qWait(150)

def capture(name):
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(w.win)
    grab.ReadFrontBufferOff()
    grab.Update()
    writer = vtk.vtkPNGWriter()
    writer.SetInputConnection(grab.GetOutputPort())
    writer.SetFileName(str(Path(__file__).with_name(name+'.png')))
    writer.Write()

app = QApplication([])
app.setStyle('Fusion')
app.setStyleSheet(STYLE)
w = Studio()
w.show()
wait()
w.preset(5)
wait()
m = w.rows[0]
print('mix',m.parts,m.is_volume,m.pore,flush=True)
assert m.parts==1 and m.is_volume and np.allclose(sample(m,[[-30,0,0],[0,0,0],[30,0,0]],m.alpha),[0,.5,1])
capture('mix')
with TemporaryDirectory() as tmp:
    export_checked(m,Path(tmp)/'PG.stl')
w.alpha_color.setChecked(False)
assert m.visual.GetPointData().GetScalars().GetName()=='design_mm'
w.preset(4)
wait()
from PyQt6.QtCore import QPoint
w.action.setCurrentIndex(3)
v = w.view
x,y = v.width()//2,v.height()//2
pos = w.actors[0][0].GetActiveCamera().GetPosition()
QTest.mousePress(v,Qt.MouseButton.LeftButton,pos=QPoint(x-90,y))
for i in range(-80,100,10):
    QTest.mouseMove(v,QPoint(x+i,y),12)
QTest.mouseRelease(v,Qt.MouseButton.LeftButton,pos=QPoint(x+90,y))
print('stroke',len(w.brushes),np.shape(w.brushes[-1][0]),flush=True)
assert len(w.brushes)==3 and np.ndim(w.brushes[-1][0])==2
assert pos==w.actors[0][0].GetActiveCamera().GetPosition()
capture('stroke')
w.undo.click()
assert len(w.brushes)==2
w.redo.click()
assert len(w.brushes)==3
w.tabs.setCurrentIndex(1)
w.curve.setCurrentIndex(3)
w.mode.setCurrentIndex(3)
QTest.qWait(100)
QTest.mouseClick(w.editor,Qt.MouseButton.LeftButton,pos=QPoint(w.editor.width()//2,42))
assert w.knots[2].value()==.75
w.run()
wait()
assert w.rows[0].is_volume
w.close()
print('PASS')
