"""显示层辅助，剖面来自三维标量场插值，测量来自三角网格。"""
import vtk
import numpy as np
from vtk.util.numpy_support import numpy_to_vtk


def section(mesh,axis,pos):
    field,origin,h = mesh.samples
    stack = np.moveaxis(field,2-axis,0)
    u = (pos-origin[axis])/h
    if not 0<=u<len(stack)-1:
        return vtk.vtkPolyData()
    j = int(u)
    layer = (1-(u-j))*stack[j]+(u-j)*stack[j+1]
    image = vtk.vtkImageData()
    base = origin.copy()
    base[axis] = pos
    if mesh.box:
        layer = layer[1:-1,1:-1]
        base += h
        base[axis] = pos
    image.SetOrigin(*base)
    image.SetSpacing(h,h,h)
    dims = list(np.array(field.shape[::-1])-(2 if mesh.box else 0))
    dims[axis] = 1
    image.SetDimensions(*dims)
    image.GetPointData().SetScalars(numpy_to_vtk(layer.ravel(),deep=True))
    geom = vtk.vtkImageDataGeometryFilter()
    geom.SetInputData(image)
    clip = vtk.vtkClipPolyData()
    clip.SetInputConnection(geom.GetOutputPort())
    clip.InsideOutOn()
    clip.Update()
    return clip.GetOutput()


def measure(mesh,cell,point):
    if not mesh.is_volume or not mesh.sheet:
        raise ValueError('请选择封闭的壁状模型')
    a,b,c = mesh.vertices[mesh.faces[cell]].astype(float)
    normal = np.cross(b-a,c-a)
    normal /= np.linalg.norm(normal)
    if mesh.locator is None:
        loc = vtk.vtkStaticCellLocator()
        loc.SetDataSet(mesh.data)
        loc.BuildLocator()
        mesh.locator = loc
    point = np.asarray(point,dtype=float)
    eps = mesh.samples[2]*1e-4
    end = point-normal*np.linalg.norm(np.ptp(mesh.bounds,axis=0))
    hit = [0.]*3
    other = vtk.reference(-1)
    ok = mesh.locator.IntersectWithLine(point-normal*eps,end,eps*.01,vtk.reference(0.),
                                        hit,[0.]*3,vtk.reference(0),other)
    if not ok or int(other)==cell:
        raise ValueError('未找到对面，请避开棱边')
    p,q,r = mesh.vertices[mesh.faces[int(other)]].astype(float)
    out = np.cross(q-p,r-p)
    if normal@out > -.5*np.linalg.norm(out):
        raise ValueError('对面倾角过大，请更换测点')
    return np.linalg.norm(point-hit),hit


def overlay(renderer,color):
    actor = vtk.vtkActor()
    actor.SetMapper(vtk.vtkPolyDataMapper())
    actor.GetMapper().ScalarVisibilityOff()
    actor.GetProperty().LightingOff()
    actor.GetProperty().SetColor(*color)
    actor.PickableOff()
    actor.VisibilityOff()
    renderer.AddActor(actor)
    return actor


def display_surface(mesh):
    """只分开切平面和曲面上的显示法线，保留拾取所需的原面顺序。"""
    if not getattr(mesh,'box',None):
        return mesh.data
    xyz = mesh.vertices
    faces = mesh.faces.astype(np.int32)
    b = np.float32(mesh.box)
    points = [xyz]
    offset = len(xyz)
    for axis in range(3):
        for side in (-b,b):
            on_plane = xyz[:,axis]==side
            selected = on_plane[mesh.faces].all(axis=1)
            ids,local = np.unique(mesh.faces[selected],return_inverse=True)
            points.append(xyz[ids])
            faces[selected] = local.reshape(-1,3)+offset
            offset += len(ids)
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(np.vstack(points),deep=True))
    cells = vtk.vtkCellArray()
    cells.SetData(3,numpy_to_vtk(faces.ravel(),deep=True))
    data = vtk.vtkPolyData()
    data.SetPoints(pts)
    data.SetPolys(cells)
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputData(data)
    normals.SplittingOff()
    normals.ConsistencyOff()
    normals.ComputeCellNormalsOff()
    normals.ComputePointNormalsOn()
    normals.Update()
    return normals.GetOutput()
