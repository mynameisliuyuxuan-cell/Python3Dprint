"""Responsive example browser; only a presentation delegate over the existing template list."""
from PyQt6.QtCore import Qt,QSize,QRect
from PyQt6.QtGui import QColor,QPen,QFont
from PyQt6.QtWidgets import QListWidget,QListView,QStyledItemDelegate,QStyle

class TileDelegate(QStyledItemDelegate):
    def sizeHint(self,option,index):
        view=self.parent();return QSize(max(180,view.gridSize().width()-8),232)
    def paint(self,painter,option,index):
        painter.save();r=option.rect.adjusted(4,4,-4,-4)
        selected=bool(option.state & QStyle.StateFlag.State_Selected)
        painter.setBrush(QColor('#304C45' if selected else '#20262E'))
        painter.setPen(QPen(QColor('#80C7B3' if selected else '#353D48'),1));painter.drawRoundedRect(r,3,3)
        icon=index.data(Qt.ItemDataRole.DecorationRole)
        image=icon.pixmap(QSize(max(40,r.width()-20),140))
        painter.drawPixmap(r.x()+(r.width()-image.width())//2,r.y()+8,image)
        font=QFont(option.font);font.setPixelSize(14);font.setWeight(QFont.Weight.Medium);painter.setFont(font);painter.setPen(QColor('#E6EBF0'))
        title=index.data(Qt.ItemDataRole.UserRole+1) or index.data()
        text=painter.fontMetrics().elidedText(title,Qt.TextElideMode.ElideRight,max(10,r.width()-24))
        painter.drawText(QRect(r.x()+12,r.y()+156,r.width()-24,24),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,text)
        font.setPixelSize(12);font.setWeight(QFont.Weight.Normal);painter.setFont(font);painter.setPen(QColor('#B3BFCC'))
        painter.drawText(QRect(r.x()+12,r.y()+184,r.width()-24,36),Qt.TextFlag.TextWordWrap,index.data(Qt.ItemDataRole.UserRole+2) or '')
        if option.state & QStyle.StateFlag.State_HasFocus:
            painter.setBrush(Qt.BrushStyle.NoBrush);painter.setPen(QPen(QColor('#B3BFCC'),1,Qt.PenStyle.DotLine));painter.drawRect(r.adjusted(3,3,-3,-3))
        painter.restore()

class ExampleGrid(QListWidget):
    def __init__(self):
        super().__init__();self.setViewMode(QListView.ViewMode.IconMode);self.setFlow(QListView.Flow.LeftToRight)
        self.setMovement(QListView.Movement.Static);self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setWrapping(True);self.setUniformItemSizes(True);self.setItemAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop);self.setSpacing(4);self.setItemDelegate(TileDelegate(self));self.columns=1
    def resizeEvent(self,event):
        super().resizeEvent(event);width=self.viewport().width()
        self.columns=3 if width>=940 else 2 if width>=530 else 1
        size=QSize(max(180,(width-8)//self.columns-8),232)
        self.setGridSize(QSize(size.width()+8,size.height()+8))
        for i in range(self.count()):self.item(i).setSizeHint(size)
        self.doItemsLayout()
