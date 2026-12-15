"""零曲面的对偶网管线。用于展示，不作为可打印实体。"""
import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy, numpy_to_vtk


def sculpture(surface, diameter, target, iterations=0, stop=None):
    from honeycomb import stats,relax
    clean = vtk.vtkCleanPolyData()
    clean.SetInputData(surface)
    clean.ConvertPolysToLinesOff()
    clean.Update()
    tri_filter = vtk.vtkTriangleFilter()
    tri_filter.SetInputConnection(clean.GetOutputPort())
    tri_filter.PassLinesOff()
    tri_filter.PassVertsOff()
    tri_filter.Update()
    mesh = tri_filter.GetOutput()
    if mesh.GetNumberOfPolys()>target:
        reduce = vtk.vtkQuadricDecimation()
        reduce.SetInputData(mesh)
        reduce.SetTargetReduction(1-target/mesh.GetNumberOfPolys())
        reduce.Update()
        mesh = reduce.GetOutput()
    pts = vtk_to_numpy(mesh.GetPoints().GetData())
    faces = vtk_to_numpy(mesh.GetPolys().GetConnectivityArray()).reshape(-1,3)
    before = stats(pts,faces)
    if iterations:
        pts,faces = relax(tri_filter.GetOutput(),pts,faces,iterations,stop)
    after = stats(pts,faces)
    centers = pts[faces].mean(axis=1)
    adjacent = {}
    for idx,tri in enumerate(faces):
        for i in range(3):
            edge = tuple(sorted((tri[i],tri[(i+1)%3])))
            adjacent.setdefault(edge,[]).append(idx)
    # 相邻三角形的重心相连；边界保留原边，接到边中点。
    lines = []
    nodes = list(centers)
    rim = {}
    for (a,b),owners in adjacent.items():
        if len(owners)==2:
            lines.append(owners)
        else:
            for v in (a,b):
                if v not in rim:
                    rim[v] = len(nodes)
                    nodes.append(pts[v])
            mid = len(nodes)
            nodes.append((pts[a]+pts[b])/2)
            lines.extend([(rim[a],mid),(mid,rim[b])])
            lines.extend((idx,mid) for idx in owners)
    points = vtk.vtkPoints()
    points.SetData(numpy_to_vtk(np.asarray(nodes),deep=True))
    cells = vtk.vtkCellArray()
    cells.SetData(2,numpy_to_vtk(np.asarray(lines,dtype=np.int64).ravel(),deep=True))
    graph = vtk.vtkPolyData()
    graph.SetPoints(points)
    graph.SetLines(cells)
    components = vtk.vtkPolyDataConnectivityFilter()
    components.SetInputData(graph)
    components.SetExtractionModeToAllRegions()
    components.Update()
    rod = vtk.vtkTubeFilter()
    rod.SetInputData(graph)
    rod.SetRadius(diameter/2)
    rod.SetNumberOfSides(12)
    rod.CappingOn()
    joint = vtk.vtkSphereSource()
    joint.SetRadius(diameter*.51)
    joints = vtk.vtkGlyph3D()
    joints.SetInputData(graph)
    joints.SetSourceConnection(joint.GetOutputPort())
    joints.ScalingOff()
    output = vtk.vtkAppendPolyData()
    output.AddInputConnection(rod.GetOutputPort())
    output.AddInputConnection(joints.GetOutputPort())
    output.Update()
    return output.GetOutput(),len(lines),before,after,components.GetNumberOfExtractedRegions()
