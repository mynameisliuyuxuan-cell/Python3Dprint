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
w.preset(4)
wait()
assert len(w.pins)==6
iren = w.win.GetInteractor()
width,height = w.win.GetSize()
for x in range(width//2,width*3//4,10):
    iren.SetEventPosition(x,height//2)
    iren.InvokeEvent('LeftButtonPressEvent')
    iren.InvokeEvent('LeftButtonReleaseEvent')
    if len(w.brushes)==3:
        break
assert len(w.brushes)==3 and len(w.pins)==9
capture('markers')
w.points.setCurrentRow(0)
w.sigma.setValue(7)
w.value.setValue(2.9)
w.edit_point()
assert w.brushes[0][1:]==(7,2.9)
w.remove()
w.cut.setValue(100)
assert len(w.pins)==6
w.cut.setValue(1)
assert not w.pins
w.cut.setValue(100)
w.n.setValue(96)
w.euclidean.setChecked(True)
w.analyse.setChecked(True)
w.inverse.setChecked(True)
w.run()
wait()
assert len(w.pins)==6
m = w.rows[0]
print('Pore',m.pore,'iterations',m.steps,'coverage',m.coverage,'MAE',m.mae,flush=True)
assert abs(m.deviation)<.005
for i,name in enumerate(('design','measured','error')):
    w.metric.setCurrentIndex(i)
    capture(name)
w.clear()
assert not w.pins
w.close()
print('PASS')
