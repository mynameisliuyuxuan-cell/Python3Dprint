"""1215 · 隐式布尔，所有长度以 mm 计。"""
from pathlib import Path
import numpy as np
import trimesh as tm
import vtk
from vtk.util.numpy_support import numpy_to_vtk, vtk_to_numpy

CAT = Path(__file__).resolve().parents[1]/'1027'/'ORIGAMI_Chat_Free.obj'
KINDS = ['P','G','D','P → G','Spinodoid 旋节型']
NAMES = [f'{k} · {m}' for m in ('柱状','壁状') for k in KINDS[:3]]

def poly(mesh):
    p = vtk.vtkPolyData()
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(np.asarray(mesh.vertices), deep=True))
    cells = vtk.vtkCellArray()
    cells.SetData(3, numpy_to_vtk(np.asarray(mesh.faces).ravel(), deep=True))
    p.SetPoints(pts)
    p.SetPolys(cells)
    return p

class WorkspaceMesh:
    """A detached world-space snapshot, not a path or a shared mutable editor mesh."""
    def __init__(self, name, mesh):
        self.name = name
        self.mesh = tm.Trimesh(mesh.vertices.copy(), mesh.faces.copy(), process=False)
        self.center = self.mesh.bounds.mean(axis=0).copy()


def load_model(path):
    internal = isinstance(path, WorkspaceMesh)
    m = path.mesh.copy() if internal else tm.load_mesh(path)
    m.merge_vertices(merge_tex=True, merge_norm=True)
    m.fix_normals(multibody=True)
    if not m.is_volume or not np.isfinite(m.vertices).all():
        raise ValueError('需要封闭、朝向一致且体积为正的实体，请检查破面。')
    if not internal and Path(path).resolve() == CAT:
        m.apply_transform(tm.transformations.rotation_matrix(np.pi/2,[1,0,0]))
    return m

def surface(field, origin, step, mask=None, box=None):
    img = vtk.vtkImageData()
    img.SetOrigin(*origin)
    img.SetSpacing(*([step]*3))
    img.SetDimensions(*field.shape[::-1])
    img.GetPointData().SetScalars(numpy_to_vtk(-field.ravel(), deep=True))
    if mask is not None:
        arr = numpy_to_vtk(mask.ravel(),deep=True)
        arr.SetName("boundary")

    iso = vtk.vtkFlyingEdges3D()
    iso.SetInputData(img)
    iso.ComputeNormalsOn()

    iso.SetValue(0,0)
    iso.Update()
    p = iso.GetOutput()
    if not p.GetNumberOfCells():
        raise ValueError('结果为空，请增大阈值或改变周期')
    if mask is not None:
        from types import SimpleNamespace
        img.GetPointData().SetScalars(arr)
        probe = vtk.vtkProbeFilter()
        probe.SetInputData(p)
        probe.SetSourceData(img)
        probe.Update()
        p = probe.GetOutput()
        p.GetPointData().SetActiveScalars("boundary")
        clip = vtk.vtkClipPolyData()
        clip.SetInputData(p)
        clip.InsideOutOn()
        clip.Update()
        q = clip.GetOutput()
        if not q.GetNumberOfCells():
            raise ValueError('当前范围没有零曲面')
        return SimpleNamespace(data=q,bounds=np.array(q.GetBounds()).reshape(3,2).T,
                               is_volume=False, sheet=False)
    if box is not None:
        # 外围一格只负责封口。将越界的边交点压回切平面，合并棱角重复点。
        xyz = vtk_to_numpy(p.GetPoints().GetData())
        b = np.float32(box)
        np.clip(xyz,-b,b,out=xyz)
        edge = np.flatnonzero((np.abs(xyz)==b).sum(axis=1)>=2)
        if len(edge):
            _,first,index = np.unique(xyz[edge],axis=0,return_index=True,return_inverse=True)
            ids = np.arange(len(xyz),dtype=np.int64)
            ids[edge] = edge[first[index]]
            f = vtk_to_numpy(p.GetPolys().GetConnectivityArray()).reshape(-1,3)
            f = ids[f]
            a,c,d = f.T
            f = f[(a!=c)&(a!=d)&(c!=d)]
            cells = vtk.vtkCellArray()
            cells.SetData(3,numpy_to_vtk(f.ravel(),deep=True))
            p.SetPolys(cells)
        p.GetPoints().Modified()
    return Result(p)


class Result:
    """每条边必须由两个方向相反的三角形共用。分段累计体积。"""
    def __init__(self,p):
        self.data = p
        self.vertices = vtk_to_numpy(p.GetPoints().GetData())
        self.faces = vtk_to_numpy(p.GetPolys().GetConnectivityArray()).reshape(-1,3)
        self.bounds = np.array(p.GetBounds()).reshape(3,2).T
        volume = 0.
        self.flat = 0
        edges = np.empty((len(self.faces),3),np.uint64)
        for j in range(0,len(self.faces),150000):
            f = self.faces[j:j+150000]
            a,b,c = (self.vertices[f].astype(float)-self.bounds[0]).transpose(1,0,2)
            normals = np.cross(b-a,c-a)
            self.flat += np.count_nonzero(~normals.any(axis=1))
            volume += np.einsum('ij,ij->',a,normals)/6
            for i in range(3):
                u,v = f[:,i],f[:,(i+1)%3]
                edges[j:j+len(f),i] = ((np.minimum(u,v)<<32) | (np.maximum(u,v)<<1) | (u>v))
        self.volume = volume
        e = edges.ravel()
        e.sort()
        self.bad = 0
        last = None
        for j in range(0,len(e),900000):
            part = e[j:j+900000]
            keys,counts = np.unique(part>>1,return_counts=True)
            if last is not None:
                if keys[0]==last:
                    counts[0] += prev
                else:
                    self.bad += int(prev!=2)
            self.bad += np.count_nonzero(counts[:-1]!=2)
            last,prev = keys[-1],counts[-1]
        self.bad += int(prev!=2)
        self.is_volume = bool(not self.flat and volume>0 and len(e)%2==0 and
            not self.bad and np.all((e[::2]^1)==e[1::2]) and not np.any(e[::2]&1))
        del edges,e,part
        self.parts = None
        if len(self.faces)<2000000:
            conn = vtk.vtkPolyDataConnectivityFilter()
            conn.SetInputData(p)
            conn.SetExtractionModeToAllRegions()
            conn.Update()
            self.parts = conn.GetNumberOfExtractedRegions()


def build(path=None, n=80, periods=3, kind=0, wall=False, low=.32,
          high=.32, shell=0., compare=False, side=48., thickness=None,
          resize=False, stop=None, pair=False, zero=False, seed=1215):
    def check():
        if stop and stop.is_set():
            raise ValueError('已取消')
    src = load_model(path) if path else tm.creation.box([side]*3)
    if path and resize:
        center = src.bounds.mean(axis=0)
        src.apply_translation(-center)
        src.apply_scale(side/max(src.extents))
        src.apply_translation(center)
    length = max(src.extents)
    h = length/n
    sharp = not path and not zero
    origin = src.bounds[0]-1.5*h
    dims = np.ceil(src.extents/h).astype(int)+4
    if sharp:
        origin = src.bounds[0]-h
        dims = np.full(3,n+3)
    axes = [np.arange(int(d))*h+o for d,o in zip(dims,origin)]
    x,y,z = [a-c for a,c in zip(axes,src.bounds.mean(axis=0))]
    if path:
        dist = vtk.vtkImplicitPolyDataDistance()
        dist.SetInput(poly(src))
    k = 2*np.pi*periods/length
    X,Y = x*k,y[:,None]*k
    a,b = np.sin(X),np.sin(Y)
    u,v = np.cos(X),np.cos(Y)
    if kind==4 and not compare:
        rng = np.random.default_rng(seed)
        directions = rng.normal(size=(64,3))
        directions /= np.linalg.norm(directions,axis=1,keepdims=True)
        phases = rng.uniform(0,2*np.pi,len(directions))
    results = []
    for i,sheet in ([(i,j) for j in (False,True) for i in range(3)] if compare else ([(kind,False),(kind,True)] if pair else [(kind,wall)])):
        field = np.empty(tuple(dims[::-1]),np.float32)
        mask = np.empty_like(field) if zero else None
        for start in range(0,len(z),12):
            check()
            sl = slice(start,start+12)
            zz = z[sl,None,None]
            t = np.clip(zz/src.extents[2]+.5,0,1)
            c,w = np.sin(zz*k),np.cos(zz*k)
            if path:
                sample = vtk.vtkSampleFunction()
                sample.SetImplicitFunction(dist)
                sample.SetModelBounds(axes[0][0],axes[0][-1],axes[1][0],axes[1][-1],
                                      axes[2][sl][0],axes[2][sl][-1])
                sample.SetSampleDimensions(dims[0],dims[1],len(zz))
                sample.ComputeNormalsOff()
                sample.Update()
                outer = vtk_to_numpy(sample.GetOutput().GetPointData().GetScalars()).reshape(field[sl].shape)
            else:
                outer = np.maximum(np.maximum(abs(x),abs(y[:,None])),abs(zz))-side/2
            p = u+v+w
            g = a*v+b*w+c*u
            if i==4:
                # 固定波数、球面均匀方向、独立随机相位；同一组波贯穿全部分块。
                f = np.zeros_like(field[sl],dtype=float)
                derive = sheet and thickness and not zero
                if derive:
                    dx,dy,dz = np.zeros((3,*f.shape))
                scale = np.sqrt(2/len(directions))
                for (nx,ny,nz),phase in zip(directions,phases):
                    angle = X*nx+Y*ny+zz*(k*nz)+phase
                    f += scale*np.cos(angle)
                    if derive:
                        s = -scale*np.sin(angle)
                        dx += nx*s
                        dy += ny*s
                        dz += nz*s
            elif i==0:
                f = p
            elif i==1:
                f = g
            elif i==2:
                f = a*b*c+a*v*w+u*b*w+u*v*c
            else:
                f = (1-t)*p+t*g
            if zero:
                mask[sl] = outer
                field[sl] = f
                continue
            level = low+(high-low)*t
            if sheet and thickness:
                # 一阶法向距离近似，梯度对实际毫米坐标求导
                if i==4:
                    grad = dx*dx+dy*dy+dz*dz
                elif i==0:
                    grad = a*a+b*b+c*c
                elif i==2:
                    grad = ((u*b*c+u*v*w-a*b*w-a*v*c)**2+
                            (a*v*c-a*b*w+u*v*w-u*b*c)**2+
                            (a*b*w-a*v*c-u*b*c+u*v*w)**2)
                else:
                    dx,dy,dz = u*v-c*a,v*w-a*b,w*u-b*c
                    if i==3:
                        dx,dy = (1-t)*(-a)+t*dx,(1-t)*(-b)+t*dy
                        dz = (1-t)*(-c)+t*dz+(g-p)/(k*src.extents[2])
                    grad = dx*dx+dy*dy+dz*dz
                level = .5*k*np.sqrt(grad)*(thickness[0]+(thickness[1]-thickness[0])*t)
            solid = (np.abs(f) if sheet else f)-level
            if shell:
                solid = np.minimum(solid,-outer-shell)
            field[sl] = solid if sharp else np.maximum(outer,solid)
        check()
        eps = 1e-5*min(h,1.)
        field[np.abs(field)<eps] = eps
        if sharp:
            for dim in range(3):
                np.moveaxis(field,dim,0)[[0,-1]] = 1
        mesh = surface(field,origin,h,mask,side/2 if sharp else None)
        mesh.box = side/2 if sharp else None
        mesh.samples = field,origin,h
        mesh.sheet = sheet
        mesh.locator = None
        results.append(mesh)
        check()
    return results,float(src.volume),length/periods,h
