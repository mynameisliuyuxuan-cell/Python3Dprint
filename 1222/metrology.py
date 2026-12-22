"""法向测量和欧氏距离；位置、距离均以 mm 表示。"""
import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy,numpy_to_vtk


def wall_distance(f,origin,h):
    step = np.broadcast_to(h,(3,))
    image = vtk.vtkImageData()
    image.SetOrigin(*origin)
    image.SetSpacing(*step)
    image.SetDimensions(*f.shape[::-1])
    image.GetPointData().SetScalars(numpy_to_vtk(f.astype('f').ravel(),deep=True))
    iso = vtk.vtkFlyingEdges3D()
    iso.SetInputData(image)
    iso.SetValue(0,0)
    iso.Update()
    if iso.GetOutput().GetNumberOfCells()==0:
        raise ValueError('无零曲面，无法求距离')
    locator = vtk.vtkImplicitPolyDataDistance()
    locator.SetInput(iso.GetOutput())
    sampling = vtk.vtkSampleFunction()
    sampling.SetImplicitFunction(locator)
    sampling.SetSampleDimensions(*f.shape[::-1])
    sampling.SetModelBounds(*np.column_stack([origin,-origin]).ravel())
    sampling.ComputeNormalsOff()
    sampling.Update()
    return np.abs(vtk_to_numpy(sampling.GetOutput().GetPointData().GetScalars()).reshape(f.shape))


def maps(m):
    if not m.is_volume:
        raise ValueError('壁厚分析要求封闭模型')
    data = m.visual
    pts = vtk_to_numpy(data.GetPoints().GetData()).astype(float)
    norm = vtk_to_numpy(data.GetPointData().GetNormals()).astype(float)
    design = vtk_to_numpy(data.GetPointData().GetArray('design_mm'))
    loc = vtk.vtkStaticCellLocator()
    loc.SetDataSet(m.data)
    loc.BuildLocator()
    eps = m.samples[2]*1e-4
    start = pts-norm*eps
    end = pts-norm*(np.linalg.norm(np.ptp(m.bounds,axis=0)))
    distances = np.full(len(pts),np.nan)
    ids = np.zeros(len(pts),int)
    hit = [0.]*3
    cell,t,sub,uvw = vtk.reference(-1),vtk.reference(0.),vtk.reference(0),[0.]*3
    import math
    for i,(a,b) in enumerate(zip(start,end)):
        if loc.IntersectWithLine(a,b,eps*.01,t,hit,uvw,sub,cell):
            distances[i] = math.dist(pts[i],hit)
            ids[i] = int(cell)
    for i in range(0,len(ids),100000):
        sl = slice(i,i+100000)
        a,b,c = m.vertices[m.faces[ids[sl]]].astype(float).transpose(1,0,2)
        n = np.cross(b-a,c-a)
        bad = (n*norm[sl]).sum(1)>=-.5*np.linalg.norm(n,axis=1)
        distances[sl][bad] = np.nan
    distances[distances<eps*2] = np.nan
    valid = np.isfinite(distances)
    if not valid.any():
        raise ValueError('没有有效对面交点')
    error = distances-design
    for name,val in [('ray_mm',distances),('error_mm',error)]:
        arr = numpy_to_vtk(val,deep=True)
        arr.SetName(name)
        data.GetPointData().AddArray(arr)
    m.coverage = valid.mean()
    m.mae = np.abs(error[valid]).mean()
    m.match = (np.abs(error[valid])<=.1).mean()
    m.p95 = np.percentile(np.abs(error[valid]),95)
