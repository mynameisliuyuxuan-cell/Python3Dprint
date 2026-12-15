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
w.spin_demo.click()
test.wait()
test.verify('spinodoid')
original = w.rows[0][1].samples[0].copy()
w.generate()
test.wait()
assert np.array_equal(original,w.rows[0][1].samples[0])
w.reseed.click()
test.wait()
assert not np.array_equal(original,w.rows[0][1].samples[0])
print('Seed test OK')
w.art_demo.click()
test.wait()
for i in (0,1,2,4):
    w.kind.setCurrentIndex(i)
    if i:
        w.generate()
        test.wait()
    m = w.rows[0][1]
    print(i,m.rods)
    assert m.rods>0 and not w.save.isEnabled()
    capture('art_'+str(i))
w.close()
