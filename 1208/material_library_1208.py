"""Small, local relief-material browser. Imports an image; never invokes AI or slicing."""
from pathlib import Path
from PyQt6.QtCore import Qt,QSize
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QDialog,QVBoxLayout,QLabel,QPushButton,QListWidgetItem
from example_grid_1208 import ExampleGrid
HERE=Path(__file__).resolve().parent
MATERIALS=(('mount_rainier_depth.png','雷尼尔山','已有灰度高度图'),('grand_canyon_depth.png','大峡谷','USGS 高程转换灰度'),
 ('crater_lake_depth.png','火山口湖','USGS 高程转换灰度'),('death_valley_depth.png','死亡谷','USGS 高程转换灰度'),
 ('mississippi_meanders_depth.png','密西西比曲流','USGS 高程转换灰度'),('china_etopo_depth.png','中国地形','已有高程灰度素材'),
 ('china_full_etopo_depth.png','中国全幅地形','已有高程灰度素材'),('china_standard_map.jpg','中国地图参考','普通图片，灰度不是海拔'),
 ('face.jpg','Face 图片','课程图片 · 灰度浮雕演示'),('face_depth.png','Face 深度图','已有深度图，无需 AI 推理'))
class MaterialLibrary(QDialog):
    def __init__(self,w):
        super().__init__(w);self.w=w;self.setWindowTitle('浮雕素材库');self.resize(820,650)
        layout=QVBoxLayout(self);note=QLabel('导入已有素材，使用灰度高度图模式。普通照片的明暗不等同于真实深度。');note.setWordWrap(True);layout.addWidget(note)
        self.list=ExampleGrid()
        for filename,title,description in MATERIALS:
            path=HERE/'assets/materials'/filename
            item=QListWidgetItem(QIcon(str(path)),title);item.setSizeHint(QSize(240,232))
            item.setData(Qt.ItemDataRole.UserRole,str(path));item.setData(Qt.ItemDataRole.UserRole+1,title);item.setData(Qt.ItemDataRole.UserRole+2,description)
            self.list.addItem(item)
        self.list.setCurrentRow(0);layout.addWidget(self.list);b=QPushButton('导入选中素材');b.clicked.connect(self.open_selected);layout.addWidget(b)
        self.list.itemDoubleClicked.connect(lambda _:self.open_selected())
    def open_selected(self):
        item=self.list.currentItem()
        if item:self.w.load_image(Path(item.data(Qt.ItemDataRole.UserRole)));self.w.mode.setCurrentIndex(1);self.accept()
def install(w):
    def show():
        d=MaterialLibrary(w);d.setStyleSheet(w.styleSheet());d.exec()
    b=QPushButton('浮雕素材库…');b.clicked.connect(show);w.relief_panel.layout().insertWidget(1,b)
