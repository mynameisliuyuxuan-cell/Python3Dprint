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
w.art_demo.click()
test.wait()
for i in (0,1,2,4):
    if i:
        w.kind.setCurrentIndex(i)
        w.generate()
        test.wait()
    m = w.rows[0][1]
    print(i,m.before,m.after,m.components,flush=True)
    assert not w.save.isEnabled()
    capture('honey_'+str(i))
    if not i:
        assert m.after[0]>m.before[0] and m.after[2]<m.before[2]
        w.weave.setCurrentIndex(1)
        w.generate()
        test.wait()
        assert w.rows[0][1].after==m.before
        capture('original_0')
        w.weave.setCurrentIndex(0)
w.close()
