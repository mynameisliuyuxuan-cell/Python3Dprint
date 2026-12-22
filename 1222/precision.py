"""精细边界：用独立的 TPMS 实体与外形求交。"""
import numpy as np
import trimesh as tm
import vtk
from fields import poly,Result

def intersect(d,t):
    s = d.p.shape
    L,B,H = d.p.dims
    if s in (2,3):
        tool = d.model
    elif s==1:
        tool = tm.creation.icosphere(subdivisions=5,radius=L/2)
    else:
        R = L/(2*np.pi)
        if s==4:
            profile = [[R-B/2,-H/2],[R+B/2,-H/2],[R+B/2,H/2],[R-B/2,H/2],[R-B/2,-H/2]]
        else:
            a = np.linspace(0,2*np.pi,97)
            profile = np.column_stack((R+B/2*np.cos(a),H/2*np.sin(a)))
            profile[-1] = profile[0]
        tool = tm.creation.revolve(profile,sections=256)
    # 边界外额外延伸，随后与独立外形网格相交。
    scalar = np.maximum(d.distance-t/2,d.outer-1.3*d.h).astype('f')
    scalar[abs(scalar)<1e-5*d.h] = 1e-5*d.h
    from fields import surface
    ext = surface(scalar,d.origin,d.h)
    base = tm.Trimesh(ext.vertices,ext.faces,process=False)
    cut = tm.boolean.intersection([base,tool],engine='manifold')
    if cut.is_empty or not cut.is_volume:
        raise ValueError('精细裁剪未得到封闭实体')
    removed = 0.
    if d.p.clean:
        groups = tm.graph.connected_components(cut.face_adjacency,nodes=np.arange(len(cut.faces)))
        if len(groups)>1:
            vols = np.bincount(np.repeat(np.arange(len(groups)),[len(g) for g in groups]),
                              weights=np.einsum('ij,ij->i',cut.triangles_center,cut.face_normals)[np.concatenate(groups)]*cut.area_faces[np.concatenate(groups)]/3)
            small = (vols>0)&(vols<vols.max()*.01)
            removed = vols[small].sum()/cut.volume
            if removed>.01:
                raise ValueError('独立碎片体积过大')
            if small.any():
                cut.update_faces(np.concatenate([g for g,b in zip(groups,small) if not b]))
                cut.remove_unreferenced_vertices()
    m = Result(poly(cut))
    if not m.is_volume:
        raise ValueError('精细裁剪拓扑检查失败')
    m.trim = removed
    return m

def normals(m):
    op = vtk.vtkPolyDataNormals()
    op.SetInputData(m.data)
    op.SetFeatureAngle(32)
    op.SplittingOn()
    op.ConsistencyOff()
    op.Update()
    return op.GetOutput()
