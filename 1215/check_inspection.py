import check_lab as test
from tpms_lab import QApplication, Lab, STYLE, vtk, np
from inspection import measure
from pathlib import Path

def capture(name):
    w.win.Render()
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
test.window = w = Lab()
w.show()
w.spin.setChecked(False)
test.wait()
w.mode.setCurrentIndex(2)
w.kind.setCurrentIndex(1)
w.mm.setChecked(True)
w.bottom.setValue(1)
w.low.setValue(0)
w.cell.click()
test.wait()
assert len(w.rows)==2 and w.count.value()==1
w.cut.setValue(50)
for i in range(3):
    w.axis.setCurrentIndex(i)
    for _,m,mapper in w.rows:
        cap = mapper.cap.GetMapper().GetInput()
        print('section',i,cap.GetNumberOfCells(),cap.GetBounds())
        assert cap.GetNumberOfCells()>0
w.axis.setCurrentIndex(0)
w.camera.SetPosition(32,-30,65)
w.camera.SetClippingRange(.01,200)
capture('pair')
r,m,mapper = w.rows[1]
assert m.is_volume
iren = w.win.GetInteractor()
w.probe.setChecked(True)
width,height = w.win.GetSize()
for x in range(int(width*.71),int(width*.87),12):
    iren.SetEventPosition(x,height//2)
    w.clicked(iren,None)
    if mapper.marker.GetVisibility():
        print(w.readout.text(),flush=True)
        break
assert mapper.marker.GetVisibility()
vals=[]
for j in range(0,len(m.faces),101):
    pt = m.vertices[m.faces[j]].mean(axis=0)
    if abs(pt).max()<6:
        try:
            vals.append(measure(m,j,pt)[0])
        except ValueError:
            pass
print('median',len(vals),np.median(vals))
assert .9<np.median(vals)<1.1
w.cut.setValue(100)
w.mode.setCurrentIndex(3)
w.generate()
test.wait()
assert not w.save.isEnabled()
capture('zero')
w.close()
