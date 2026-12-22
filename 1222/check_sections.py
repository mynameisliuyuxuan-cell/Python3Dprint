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
for axis in (0,1,2):
    w.axis.setCurrentIndex(axis)
    for value in (25,50,73):
        w.cut.setValue(value)
        assert all(m.cap.GetVisibility() for _,m in w.actors)
w.axis.setCurrentIndex(1)
w.cut.setValue(50)
w.fit()
w.win.Render()
capture('section')
w.flat.setChecked(True)
print(w.readout.text())
capture('flat')
for i in (1,2,3):
    w.preset(i)
    wait()
    w.cut.setValue(50)
    w.flat.setChecked(True)
    print(i,w.readout.text(),flush=True)
    assert all(m.cap.GetVisibility() for _,m in w.actors)
    capture('flat'+str(i))
    w.flat.setChecked(False)
    if i==1:
        capture('sphere')
w.close()
