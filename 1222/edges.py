"""边界对齐的实体与剖切显示。"""
import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy,numpy_to_vtk


def box_mesh(field,origin,step,dims):
    from fields import Result
    image = vtk.vtkImageData()
    image.SetDimensions(*field.shape[::-1])
    image.SetSpacing(*step)
    image.SetOrigin(*origin)
    image.GetPointData().SetScalars(numpy_to_vtk(-field.ravel(),deep=True))
    iso = vtk.vtkFlyingEdges3D()
    iso.SetInputData(image)
    iso.ComputeNormalsOff()
    iso.Update()
    p = iso.GetOutput()
    if not p.GetNumberOfCells():
        raise ValueError('当前参数没有实体')
    pts = vtk_to_numpy(p.GetPoints().GetData())
    bound = np.float32(dims/2)
    np.clip(pts,-bound,bound,out=pts)
    p.GetPoints().Modified()
    clean = vtk.vtkCleanPolyData()
    clean.SetInputData(p)
    clean.ConvertLinesToPointsOff()
    clean.ConvertPolysToLinesOff()
    clean.Update()
    triangles = vtk.vtkTriangleFilter()
    triangles.SetInputConnection(clean.GetOutputPort())
    triangles.PassVertsOff()
    triangles.PassLinesOff()
    triangles.Update()
    return Result(triangles.GetOutput())


def shaded(m):
    # 分离切面法线，保留业务网格和拾取索引
    if m.box is None:
        return m.data
    data = vtk.vtkPolyData()
    faces = m.faces.astype(np.int32)
    chunks = [m.vertices]
    offset = len(m.vertices)
    for axis,r in enumerate(np.float32(m.box)):
        for plane in (-r,r):
            selected = (m.vertices[:,axis]==plane)[m.faces].all(axis=1)
            ids,index = np.unique(m.faces[selected],return_inverse=True)
            faces[selected] = index.reshape(-1,3)+offset
            chunks.append(m.vertices[ids])
            offset += len(ids)
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(np.vstack(chunks),deep=True))
    data.SetPoints(pts)
    cells = vtk.vtkCellArray()
    cells.SetData(3,numpy_to_vtk(faces.ravel(),deep=True))
    data.SetPolys(cells)
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputData(data)
    normals.SplittingOff()
    normals.ConsistencyOff()
    normals.Update()
    return normals.GetOutput()


def cap_actor(r):
    actor = vtk.vtkActor()
    mapper = vtk.vtkPolyDataMapper()
    mapper.ScalarVisibilityOff()
    actor.SetMapper(mapper)
    actor.PickableOff()
    actor.GetProperty().LightingOff()
    actor.GetProperty().SetColor(1,.76,.31)
    actor.VisibilityOff()
    r.AddActor(actor)
    return actor


def cut_face(m,plane):
    # 避开恰好穿过顶点的退化截线，同时更新实际显示裁剪平面。
    origin = np.array(plane.GetOrigin())
    for delta in (0,.0005,-.0005,.003,-.003,.01):
        plane.SetOrigin(*(origin+np.array(plane.GetNormal())*delta*m.samples[2]))
        result = triangulate(m,plane)
        if result is not None and result.GetNumberOfPolys():
            return result
    plane.SetOrigin(*origin)
    return None


def triangulate(m,plane):
    cutter = vtk.vtkCutter()
    cutter.SetCutFunction(plane)
    cutter.SetInputData(m.data)
    cutter.Update()
    if not cutter.GetOutput().GetNumberOfLines():
        return None
    fill = vtk.vtkContourTriangulator()
    fill.SetInputConnection(cutter.GetOutputPort())
    fill.Update()
    if fill.GetTriangulationError():
        return None
    return fill.GetOutput()
