"""屏幕尺寸固定的世界坐标标记，不参与拾取和导出。"""
import vtk


def pin(renderer, point, number, selected):
    actors = []
    radius = 13 if selected else 10
    for size,color in [(radius+2,(.045,.06,.08)),(radius,(1,.85,.12) if selected else (.95,1,1))]:
        disk = vtk.vtkRegularPolygonSource()
        disk.SetNumberOfSides(36)
        disk.SetRadius(size)
        mapper = vtk.vtkPolyDataMapper2D()
        mapper.SetInputConnection(disk.GetOutputPort())
        actor = vtk.vtkActor2D()
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(*color)
        actors.append(actor)
    label = vtk.vtkTextActor()
    label.SetInput(str(number))
    prop = label.GetTextProperty()
    prop.SetJustificationToCentered()
    prop.SetVerticalJustificationToCentered()
    prop.SetFontSize(16 if selected else 14)
    prop.SetBold(True)
    prop.SetColor(.04,.06,.09)
    actors.append(label)
    for actor in actors:
        actor.GetPositionCoordinate().SetCoordinateSystemToWorld()
        actor.GetPositionCoordinate().SetValue(*point)
        actor.PickableOff()
        renderer.AddViewProp(actor)
    return actors
