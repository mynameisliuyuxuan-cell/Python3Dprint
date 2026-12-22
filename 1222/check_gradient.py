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
with TemporaryDirectory() as temp:
    for i,name in enumerate(('linear','sphere','cat','ring','local')):
        if i:
            w.preset(i)
        wait()
        capture(name)
        for j,m in enumerate(w.rows):
            print(name,j,m.is_volume,len(m.faces),m.parts,round(m.pore,4),m.span,flush=True)
            assert m.is_volume
            export_checked(m,Path(temp)/f'回读 {i}-{j}.stl')
        if i==3:
            pts = m.vertices[m.faces]
            assert ((pts[:,:,0].max(1)<0)&(pts[:,:,1].min(1)<0)&(pts[:,:,1].max(1)>0)).any()
            assert m.bad==0
    w.action.setCurrentIndex(2)
    iren = w.win.GetInteractor()
    width,height = w.win.GetSize()
    for x in range(width//2,width*3//4,10):
        iren.SetEventPosition(x,height//2)
        w.clicked(iren,None)
        if len(w.brushes)>2:
            break
    assert len(w.brushes)==3 and not w.save.isEnabled()
    w.action.setCurrentIndex(1)
    w.clicked(iren,None)
    print(w.readout.text())
    w.inverse.setChecked(True)
    w.run()
    wait()
    print('target .70',w.rows[-1].pore)
    assert abs(w.rows[-1].pore-.7)<.05
    w.filename = lambda ext:str(Path(temp)/'截面.csv')
    w.profile()
    assert (Path(temp)/'截面.csv').stat().st_size>100
    w.filename = lambda ext:str(Path(temp)/'批量.csv')
    w.batch_start()
    wait()
    assert len((Path(temp)/'批量.csv').read_text(encoding='utf-8-sig').splitlines())==5
w.close()
print('PASS')
