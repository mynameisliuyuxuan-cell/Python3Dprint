"""局部画笔工具和五点插值曲线。"""
import numpy as np
import vtk
from PyQt6.QtCore import Qt, QEvent, QPointF
from PyQt6.QtWidgets import QWidget
from PyQt6.QtGui import QPainter,QColor,QPen
from vtk.util.numpy_support import numpy_to_vtk


class Curve(QWidget):
    def __init__(self,knots):
        super().__init__()
        self.knots = knots
        self.index = None
        self.setFixedHeight(154)
        self.setMinimumWidth(195)
        self.setCursor(Qt.CursorShape.CrossCursor)
        for w in knots:
            w.valueChanged.connect(lambda _: self.update())

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor('#151a21'))
        width = self.width()-32
        pts = []
        for i,w in enumerate(self.knots):
            x = 16+i*width/4
            p.setPen(QColor('#35404d'))
            p.drawLine(int(x),16,int(x),120)
            p.drawLine(16,16+i*26,self.width()-16,16+i*26)
            p.setPen(QColor('#afbecc'))
            p.drawText(int(x)-10,143,str(i*25))
            pts.append(QPointF(x,120-104*w.value()))
        p.setPen(QPen(QColor('#83dbc5'),2))
        for a,b in zip(pts,pts[1:]):
            p.drawLine(a,b)
        for i,q in enumerate(pts):
            p.setBrush(QColor('#ffcd52' if i==self.index else '#d8fff5'))
            p.drawEllipse(q,5,5)

    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            self.index = min(4,max(0,round((e.position().x()-16)*4/(self.width()-32))))
            self.mouseMoveEvent(e)

    def mouseMoveEvent(self,e):
        if self.index is not None:
            self.knots[self.index].setValue((120-e.position().y())/104)
            self.update()

    def mouseReleaseEvent(self,e):
        self.mouseMoveEvent(e)
        self.index = None
        self.update()


def influence(points,x,y,z,sigma):
    pts = np.reshape(points,(-1,3))
    if len(pts)==1:
        a,b,c = pts[0]
        return np.exp(-((x-a)**2+(y-b)**2+(z-c)**2)/(2*sigma*sigma))
    # 一笔只取最强影响，避免依赖操作系统的鼠标事件频率。
    axes = [v.ravel() for v in (z,y,x)]
    w = np.zeros(tuple(map(len,axes)))
    for center in pts:
        spans = []
        squares = []
        for axis,pos in zip(axes,center[::-1]):
            start,end = np.searchsorted(axis,[pos-5*sigma,pos+5*sigma])
            spans.append(slice(start,end))
            squares.append((axis[start:end]-pos)**2)
        a,b,c = squares
        patch = w[tuple(spans)]
        np.maximum(patch,np.exp(-(a[:,None,None]+b[None,:,None]+c)/(2*sigma**2)),out=patch)
    return w


def guide(r,pts,sigma,plane,active):
    src = vtk.vtkSphereSource()
    src.SetRadius(sigma)
    src.SetThetaResolution(20)
    src.SetPhiResolution(16)
    data = vtk.vtkPolyData()
    points = vtk.vtkPoints()
    points.SetData(numpy_to_vtk(np.asarray(pts,dtype=float),deep=True))
    data.SetPoints(points)
    mapper = vtk.vtkGlyph3DMapper()
    mapper.SetInputData(data)
    mapper.SetSourceConnection(src.GetOutputPort())
    mapper.ScalingOff()
    if plane is not None:
        mapper.AddClippingPlane(plane)
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.PickableOff()
    prop = actor.GetProperty()
    prop.LightingOff()
    prop.SetColor(1,.82,.1)
    if active:
        prop.SetOpacity(.13 if len(pts)==1 else .045)
    r.AddActor(actor)
    return actor


class PaintTools:
    def checkpoint(self):
        self.history.append(tuple(self.brushes))
        self.history = self.history[-40:]
        self.future.clear()
        self.update_history()

    def update_history(self):
        self.undo.setEnabled(bool(self.history))
        self.redo.setEnabled(bool(self.future))

    def restore(self,back):
        src,dst = (self.history,self.future) if back else (self.future,self.history)
        if not src or self.job or self.painting:
            return
        dst.append(tuple(self.brushes))
        self.brushes = list(src.pop())
        self.points.blockSignals(True)
        self.points.clear()
        self.points.addItems([self.point_label(i) for i in range(len(self.brushes))])
        self.points.setCurrentRow(len(self.brushes)-1)
        self.points.blockSignals(False)
        self.selected(self.points.currentRow())
        self.update_history()
        self.dirty()

    def eventFilter(self,obj,event):
        if obj is not self.view:
            return False
        typ = event.type()
        if typ==QEvent.Type.MouseButtonRelease and event.button()==Qt.MouseButton.LeftButton and self.painting:
            self.painting = False
            if self.trace:
                self.add(tuple(self.trace),self.sigma.value(),self.value.value())
                self.readout.setText(f'第 {len(self.brushes)} 笔 · {len(self.trace)} 个采样位置 · 生成后生效')
            self.trace = []
            self.draw_pins()
            return True
        if typ==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton:
            if self.job or self.flat.isChecked() or self.tabs.currentIndex()!=2 or self.action.currentIndex()==0:
                return False
            self.painting = True
            self.trace = []
        elif typ!=QEvent.Type.MouseMove or not self.painting:
            return False
        elif self.action.currentIndex()!=3:
            return True
        iren = self.win.GetInteractor()
        p = event.position()
        width,height = self.win.GetSize()
        iren.SetEventPosition(int(p.x()*width/self.view.width()),height-1-int(p.y()*height/self.view.height()))
        self.clicked(iren,None)
        return True

    def stroke_sample(self,point):
        if self.trace and np.linalg.norm(np.subtract(point,self.trace[-1]))<self.sigma.value()*.35:
            return
        if len(self.trace)>=256:
            self.readout.setText('单笔已达 256 个采样位置，请松开后续画')
            return
        self.trace.append(tuple(point))
        self.draw_pins()
        self.readout.setText(f'绘制中 · {len(self.trace)} 个位置 · 松开合为一笔')
