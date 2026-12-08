"""LayerLab P3: display-only VTK policy, independent of mesh processing.

No business-model mapper input, vertex, camera, transform or scalar array is modified.
Only the independent display grid receives cell colors.
Flat interpolation deliberately preserves mechanical edges and mesh detail.
"""
import vtk
import os
from pathlib import Path
from PyQt6.QtCore import QObject, QTimer, QSize, Qt
from PyQt6.QtGui import QIcon, QPixmap, QColor
from PyQt6.QtWidgets import QLabel, QSizePolicy
from final_ui_1208 import line_icon

ROLE_COLORS = {'A': (.68,.73,.76), 'B': (.47,.67,.83), 'result': (.49,.70,.64)}

class ViewportStyle(QObject):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        r = w.renderer
        r.GradientBackgroundOff()
        r.SetBackground(.105,.122,.145)
        r.AutomaticLightCreationOff()
        r.RemoveAllLights()
        self.lights = []
        for position, intensity in (((-1,1,2), .85), ((1,.2,.7), .12), ((0,-1,.4), .04)):
            light = vtk.vtkLight()
            light.SetLightTypeToCameraLight()
            light.SetPosition(*position)
            light.SetFocalPoint(0,0,0)
            light.SetIntensity(intensity)
            light.SetColor(1,1,1)
            r.AddLight(light)
            self.lights.append(light)
        # Stable native FXAA. MSAA stays disabled for compatibility with peeling.
        w.render_window.SetMultiSamples(0)
        r.SetUseFXAA(True)
        # Color cells on an independent display copy: no coincident duplicate lines.
        original = w.bed_grid.GetMapper().GetInput()
        grid = vtk.vtkPolyData(); grid.DeepCopy(original)
        colors = vtk.vtkUnsignedCharArray(); colors.SetNumberOfComponents(3)
        for i in range(grid.GetNumberOfCells()):
            cell = grid.GetCell(i)
            a,b = (grid.GetPoint(cell.GetPointId(j)) for j in (0,1))
            coordinate = a[0] if a[0] == b[0] else a[1]
            colors.InsertNextTuple3(*((70,82,95) if coordinate % 50 == 0 else (39,47,57)))
        grid.GetCellData().SetScalars(colors)
        w.bed_grid.GetMapper().SetInputData(grid)
        w.bed_grid.GetMapper().SetScalarModeToUseCellData()
        w.bed_grid.GetMapper().ScalarVisibilityOn()
        w.bed_grid.GetProperty().LightingOff()
        p = w.selection_actor.GetProperty(); p.LightingOff(); p.SetColor(.65,.85,.78)
        self.empty_guide = vtk.vtkTextActor()
        self.empty_guide.SetInput('LayerLab\n打开工程或导入 STL，开始模型加工')
        text = self.empty_guide.GetTextProperty()
        text.SetFontFamily(vtk.VTK_FONT_FILE)
        text.SetFontFile(str(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/msyh.ttc'))
        text.SetFontSize(18); text.SetColor(.63,.69,.74)
        text.SetJustificationToCentered(); text.SetVerticalJustificationToCentered()
        self.empty_guide.GetPositionCoordinate().SetCoordinateSystemToNormalizedViewport()
        self.empty_guide.GetPositionCoordinate().SetValue(.5,.55)
        self.empty_guide.PickableOff(); r.AddViewProp(self.empty_guide)
        self.install_details()
        self.timer = QTimer(self); self.timer.setInterval(250)
        self.timer.timeout.connect(self.sync_details); self.timer.start()
        self.apply(); self.sync_details()

    def apply(self):
        w = self.w
        for key, actor in w.edit_actors.items():
            p = actor.GetProperty(); p.SetColor(*ROLE_COLORS[key])
            p.SetInterpolationToFlat(); p.SetAmbient(.12); p.SetDiffuse(.80)
            p.SetSpecular(.08); p.SetSpecularPower(32)
            if p.GetRepresentation() == vtk.VTK_WIREFRAME:
                p.LightingOff(); p.SetLineWidth(1.5)
            else: p.LightingOn()
        relief = w.tabs.currentWidget() is not w.edit_panel and getattr(w, 'image_path', None) is not None and w.current_path == w.image_path and w.relief_status.text().startswith('浮雕已生成')
        for light, intensity in zip(self.lights, (.95,.07,.02) if relief else (.90,.12,.04)):
            light.SetIntensity(intensity)
        # Inherited actor is used for relief and slice source: preserve LUT/colors.
        p = w.actor.GetProperty(); p.SetAmbient(.08 if relief else .12); p.SetDiffuse(.86 if relief else .80)
        p.SetSpecular(.04); p.SetSpecularPower(32)
        # Tool silhouettes, coincident topology offsets and preview opacity survive.
        self.empty_guide.SetVisibility(w.tabs.currentWidget() is w.edit_panel
            and not any(m is not None for m in w.sources.values()) and not w.current_path)

    def install_details(self):
        w = self.w
        w.edit_panel.setObjectName('editingPanel')
        w.object_list.setIconSize(QSize(16,16))
        w.setStyleSheet(w.styleSheet()+'''
            QWidget {color:#E6EBF0;}
            QScrollArea, QWidget#objectsPanel, QWidget#editingPanel, QWidget#workspacePage {background:#252B33;}
            QLabel[textRole="secondary"], QLabel#objectMeta {color:#BDC8D3;}
            QToolButton#foldHeading {color:#E6EBF0;}
            QListWidget#objectList {background:#20262E;border-color:#353D48;}
            QListWidget#objectList::item {padding:5px 8px;}
            QLabel#viewportNotice {color:#D0DCE5;padding:4px 0;}
        ''')
        w.transform_stack.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
        for i in range(w.transform_stack.count()):
            w.transform_stack.widget(i).layout().setAlignment(Qt.AlignmentFlag.AlignTop)
        shapes = (
            '<circle cx="9" cy="12" r="6" fill="#829f96"/><circle cx="15" cy="12" r="6" fill="#829f96"/>',
            '<defs><mask id="cut"><rect width="24" height="24" fill="white"/><circle cx="15" cy="12" r="6" fill="black"/></mask></defs><circle cx="9" cy="12" r="6" fill="#829f96" mask="url(#cut)"/><circle cx="15" cy="12" r="6"/>',
            '<defs><clipPath id="overlap"><circle cx="9" cy="12" r="6"/></clipPath></defs><circle cx="15" cy="12" r="6" fill="#829f96" clip-path="url(#overlap)"/><circle cx="9" cy="12" r="6"/><circle cx="15" cy="12" r="6"/>')
        for i, shape in enumerate(shapes):
            b = w.boolean_choices.button(i); b.setIcon(line_icon(shape)); b.setIconSize(QSize(24,24))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.role_icons = [line_icon(s) for s in (
            '<path d="m12 2 9 5v10l-9 5-9-5V7Zm-9 5 9 5 9-5m-9 5v10"/>',
            '<path d="M7 4h10v16H7zM4 8h16M4 16h16"/>',
            '<path d="m4 12 5 5L20 6"/>')]
        self.path_stats = QLabel(); self.path_stats.setWordWrap(True)
        self.path_stats.setProperty('textRole','secondary')
        w.playback_panel.layout().insertWidget(0,self.path_stats)
        for role, toggle in w.path_toggles.items():
            pix = QPixmap(12,12)
            color = QColor.fromRgbF(*w.path_actors[role].GetProperty().GetColor())
            pix.fill(color); toggle.setIcon(QIcon(pix)); toggle.setIconSize(QSize(12,12))
        self.relief_notice = QLabel(); self.relief_notice.setWordWrap(True)
        self.relief_notice.setObjectName('viewportNotice')
        w.relief_panel.layout().insertWidget(1,self.relief_notice)

    def sync_details(self):
        w = self.w
        for i,key in enumerate(('A','B','result')):
            item = w.object_list.item(i)
            if item is None: continue
            item.setIcon(self.role_icons[i])
            mesh = w.world.get(key) if key != 'result' else w.result
            role = ('主体 A','工具 B','加工结果')[i]
            state = '未载入' if mesh is None else ('空结果' if len(mesh.faces)==0 else f'{len(mesh.faces):,} 个三角面')
            item.setToolTip(f'{role} · {state}')
        height = sum(w.object_list.sizeHintForRow(i) for i in range(w.object_list.count())) + 2*w.object_list.frameWidth() + 4
        if w.object_list.height() != height: w.object_list.setFixedHeight(height)
        if w.layers:
            i = max(0,min(w.active_layer-1,len(w.layers)-1)); z = w.layers[i][0]
            previous = w.layers[i-1][0] if i else 0
            self.path_stats.setText(f'第 {i+1}/{len(w.layers)} 层 · Z {z:g} mm\n本层厚度 {z-previous:g} mm · 总路径 {w.layer_ends[-1]:,} 段')
        else: self.path_stats.setText('尚无切片路径 · 请先完成切片')
        pending = bool(getattr(w,'image_path',None)) and not w.relief_status.text().startswith('浮雕已生成')
        self.relief_notice.setVisible(pending)
        self.relief_notice.setText('当前图片尚未生成浮雕。中央视窗保留已有模型，不是本次图片的生成结果。' if w.current_path else '当前图片尚未生成浮雕，请先生成再查看。')


def install(w):
    w.viewport_style = ViewportStyle(w)
