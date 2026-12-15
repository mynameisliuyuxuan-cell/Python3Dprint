from tpms_lab import Lab, QApplication, STYLE, export_checked
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from PyQt6.QtTest import QTest
from vtk.util.numpy_support import vtk_to_numpy
import vtk

def wait():
    end = time.monotonic()+90
    while window.job:
        QTest.qWait(60)
        assert time.monotonic()<end
    assert window.valid,window.status.text()
    QTest.qWait(250)

def verify(name):
    window.win.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(window.win)
    grab.ReadFrontBufferOff()
    grab.Update()
    pixels = vtk_to_numpy(grab.GetOutput().GetPointData().GetScalars())
    assert (pixels[:,1]>65).sum()>10000
    writer = vtk.vtkPNGWriter()
    writer.SetInputConnection(grab.GetOutputPort())
    writer.SetFileName(str(Path(__file__).with_name(name+'.png')))
    writer.Write()
    with TemporaryDirectory() as folder:
        for i,(_,m,_) in enumerate(window.rows):
            window.pick.setCurrentIndex(i)
            assert window.save.isEnabled()
            check = export_checked(m,Path(folder)/f'回读 {i}.stl')
            print(name,i,len(check.faces),round(check.volume,2),flush=True)

if __name__=='__main__':
    app = QApplication([])
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    window = Lab()
    window.show()
    window.spin.setChecked(False)
    wait()
    verify('six')
    window.mode.setCurrentIndex(1)
    window.kind.setCurrentIndex(3)
    window.shape.setCurrentIndex(1)
    window.wall.setCurrentIndex(1)
    window.gradient.setChecked(True)
    window.shell.setValue(1.2)
    window.count.setValue(6)
    window.quality.setCurrentIndex(2)
    window.res.setValue(144)
    assert not window.save.isEnabled()
    window.run.click()
    wait()
    window.axis.setCurrentIndex(1)
    window.cut.setValue(50)
    verify('cat_cut')
    window.close()
