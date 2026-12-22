"""1222 空间参数场。长度 mm，坐标以包围盒中心为原点。"""
import sys
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy, numpy_to_vtk

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'1215'))
from fields import surface, CAT, load_model, poly
from inspection import measure
from tpms_lab import export_checked

SHAPES = ['长方体','球体','折纸猫','导入 STL / OBJ','圆环 · 矩形截面','圆环 · 椭圆截面','展开条带']
MODES = ['均质','沿 X','沿 Y','沿 Z','任意方向','球形径向','绕 Z 轴径向','距表面 · 内到外']
KINDS = ['P','G','D','P → G','G → D','P → G → D','旋节型','双结构过渡']
CURVES = ['线性','平滑','幂函数','自定义五点']
DEFAULT = dict(start=0,end=1,axis=1,center=.5,width=.5,smooth=True,euclidean=False,analyse=False,precise=True,clean=True,shape=0,kind=1,dims=(48.,36.,36.),pitch=12.,n=112,mode=3,
               direction=(1,1,1),lo=1.,hi=2.6,curve=0,power=2.,knots=(0,.1,.5,.9,1),
               reverse=False,brushes=(),file=None,stretch=1.,seed=1215)

def domain(p):
    s = p.shape
    ring = s in (4,5)
    L,B,H = p.dims
    if s in (4,5,6) and (L/np.pi-B<2*p.pitch/5 or L<p.pitch*3):
        raise ValueError('请增加展开长度或减小径向宽度，保证内孔及至少三个整周期')
    radius = L/(2*np.pi)
    dims = np.array([L,B,H],float)
    if ring:
        dims[:2] = 2*radius+B
    if s==1:
        dims[:] = L
    if s in (2,3):
        if s==3 and not p.file:
            raise ValueError('请先选择模型')
        model = load_model(CAT if s==2 else p.file)
        model.apply_translation(-model.bounds.mean(axis=0))
        dims = model.extents.copy()
    h = max(dims)/p.n
    if s==6:
        h = (L/np.pi+B)/p.n
    counts = np.ceil(dims/h).astype(int)+4
    if np.prod(counts)>4800000 or max(counts)>3000:
        raise ValueError('采样量过大，请降低长边格数')
    if s in (0,6):
        counts -= 1
        h = dims/(counts-3)
    origin = -(counts-1)*h/2
    x,y,z = [np.arange(i)*step+o for i,o,step in zip(counts,origin,np.broadcast_to(h,(3,)))]
    x,y,z = x[None,None,:],y[None,:,None],z[:,None,None]
    if s in (2,3):
        dist = vtk.vtkImplicitPolyDataDistance()
        dist.SetInput(poly(model))
        sample = vtk.vtkSampleFunction()
        sample.SetImplicitFunction(dist)
        sample.SetModelBounds(*np.column_stack([origin,-origin]).ravel())
        sample.SetSampleDimensions(*counts)
        sample.ComputeNormalsOff()
        sample.Update()
        outer = vtk_to_numpy(sample.GetOutput().GetPointData().GetScalars()).reshape(tuple(counts[::-1])).copy()
        volume = model.volume
    elif ring:
        r = np.hypot(x,y)-radius
        outer = np.maximum(abs(r)-B/2,abs(z)-H/2)
        volume = L*B*H
        if s==5:
            outer = (np.hypot(r/(B/2),z/(H/2))-1)*min(B,H)/2
            volume *= np.pi/4
    elif s==1:
        outer = np.sqrt(x*x+y*y+z*z)-L/2
        volume = np.pi*L**3/6
    else:
        outer = np.maximum(np.maximum(abs(x)-L/2,abs(y)-B/2),abs(z)-H/2)
        volume = L*B*H
    if s in (0,6):
        outer[abs(outer)<1e-9] = 0
    return x,y,z,dims,h,origin,outer,volume,model if s in (2,3) else None

def gradient(p,x,y,z,dims,outer):
    if p.mode==0:
        return np.zeros_like(outer)
    if p.mode<=4:
        v = np.array(p.direction if p.mode==4 else np.eye(3)[p.mode-1])
        span = abs(v)@dims
        if span==0:
            raise ValueError('方向向量不能为零')
        t = .5+(x*v[0]+y*v[1]+z*v[2])/span
    elif p.mode<=6:
        t = np.sqrt(x*x+y*y+(z*z if p.mode==5 else 0))
        t = t/max(1e-9,np.max(np.broadcast_to(t,outer.shape)[outer<=0]))
    else:
        t = 1-outer/outer.min()
    t = np.clip(t,0,1)
    if p.reverse:
        t = 1-t
    if p.curve==1:
        t = t*t*(3-2*t)
    elif p.curve==2:
        t = t**p.power
    elif p.curve==3:
        t = np.interp(t,np.linspace(0,1,5),p.knots)
    return np.broadcast_to(t,outer.shape)

def compute(options):
    p = SimpleNamespace(**{**DEFAULT,**options})
    x,y,z,dims,h,origin,outer,volume,model = domain(p)
    if outer.min()>=0:
        raise ValueError('采样未覆盖实体，请提高精度')
    t = gradient(p,x,y,z,dims,outer)
    thickness = p.lo+(p.hi-p.lo)*t
    from painting import influence
    for points,sigma,target in p.brushes:
        w = influence(points,x,y,z,sigma)
        thickness += (target-thickness)*w
    L,B,H = p.dims
    ring = p.shape in (4,5)
    turns = round(L/p.pitch) if ring or p.shape==6 else None
    pitch = L/turns if turns else p.pitch
    k = 2*np.pi/pitch
    if ring:
        if p.kind==6:
            raise ValueError('随机场不能保证首尾周期匹配，请选 P、G、D 或混合曲面')
        X = turns*np.arctan2(y,x)
        Y = k*(np.hypot(x,y)-L/(2*np.pi))
    else:
        X,Y = x*k,y*k
        if turns:
            X = X+np.pi*turns
    # 积分频率，避免直接令相位等于 z / 周期(z) 造成额外压缩。
    q = p.stretch
    Z = k*(z+(q-1)*((z+dims[2]/2)**2/(2*dims[2])))
    a,b,c = np.sin(X),np.sin(Y),np.sin(Z)
    u,v,w = np.cos(X),np.cos(Y),np.cos(Z)
    P,G,D = u+v+w,a*v+b*w+c*u,a*b*c+a*v*w+u*b*w+u*v*c
    alpha = None
    if p.kind==7:
        if p.start==p.end:
            raise ValueError('起点、终点请选择不同的结构')
        settings = SimpleNamespace(mode=p.axis,reverse=False,curve=0,direction=p.direction)
        coordinate = gradient(settings,x,y,z,dims,outer)
        alpha = np.clip((coordinate-p.center)/p.width+.5,0,1)
        if p.smooth:
            alpha = alpha*alpha*(3-2*alpha)
        fields = (P,G,D)
        f = (1-alpha)*fields[p.start]+alpha*fields[p.end]
    elif p.kind<3:
        f = (P,G,D)[p.kind]
    elif p.kind==6:
        rng = np.random.default_rng(p.seed)
        f = np.zeros_like(outer)
        for vec in rng.normal(size=(48,3)):
            i,j,l = vec/np.linalg.norm(vec)
            f += np.cos(i*X+j*Y+l*Z+rng.uniform(0,2*np.pi))/np.sqrt(24)
    else:
        r = np.clip(z/dims[2]+.5,0,1)
        if p.kind==5:
            f = P*np.maximum(1-2*r,0)+G*(1-abs(2*r-1))+D*np.maximum(2*r-1,0)
        else:
            left,right = (P,G) if p.kind==3 else (G,D)
            f = left*(1-r)+right*r
    norm = np.sqrt(sum(g*g for g in np.gradient(f,*np.atleast_1d(h)[::-1])))
    distance = np.abs(f)/np.maximum(norm,1e-9)
    if p.euclidean:
        from metrology import wall_distance
        distance = wall_distance(f,origin,h)
    return SimpleNamespace(alpha=alpha,model=model,dims=dims,p=p,z=z,outer=outer,volume=volume,h=h,origin=origin,thickness=thickness,distance=distance,pitch=pitch,turns=turns,q=q)

def solve(d,target=None):
    t = d.thickness
    inside = d.outer<=0
    factor = 1.
    if target is not None:
        factor = float(np.quantile(2*d.distance[inside]/t[inside],1-target))
        t = t*factor
    box = d.p.shape in (0,6)
    field = (np.where(inside,d.distance-t/2,1.) if box else np.maximum(d.outer,d.distance-t/2)).astype('f')
    h = float(np.max(d.h))
    field[abs(field)<1e-5*h] = 1e-5*h
    removed = 0
    if d.p.clean:
        occupied = (field<0).astype('B')
        img = vtk.vtkImageData()
        img.SetDimensions(*occupied.shape[::-1])
        img.GetPointData().SetScalars(numpy_to_vtk(occupied.ravel(),deep=True))
        conn = vtk.vtkImageConnectivityFilter()
        conn.SetInputData(img)
        conn.SetScalarRange(1,1)
        conn.SetExtractionModeToLargestRegion()
        conn.Update()
        drop = (occupied>0)&(vtk_to_numpy(conn.GetOutput().GetPointData().GetScalars()).reshape(field.shape)==0)
        removed = drop.sum()/max(1,occupied.sum())
        if removed>.01:
            raise ValueError(f'非主体占材料采样点 {removed:.1%}，超过 1%，请提高精度或关闭碎片过滤')
        field[drop] = abs(field[drop])
    from edges import box_mesh
    m = box_mesh(field,d.origin,d.h,d.dims) if box else surface(field,d.origin,d.h)
    m.detail = '平面锐边' if box else '采样裁剪'
    if d.p.precise and not box:
        from precision import intersect
        try:
            m = intersect(d,t)
            m.detail = f'精细求交 · 去除 {m.trim:.3%} 体积'
        except (ValueError,RuntimeError) as error:
            m.detail = '回退采样裁剪 · '+str(error)[:38]
    m.step = d.h
    m.removed = removed
    m.samples = field,d.origin,h
    m.sheet,m.locator,m.box = True,None,d.dims/2 if box else None
    m.factor,m.turns = factor,d.turns
    m.pore = 1-m.volume/d.volume
    m.span = float(t[inside].min()),float(t[inside].max())
    m.profile = []
    for z,mask,solid,th in zip(d.z.ravel(),inside,field,t):
        if mask.any():
            m.profile.append((float(z),float(th[mask].mean()),float((solid[mask]>0).mean())))
    m.alpha = d.alpha
    m.inside = inside
    m.t = t.astype('f')
    m.warning = m.span[0]<2*h or d.pitch/max(d.q,1)<12*h
    return m

def sample(m,pts,values=None):
    _,origin,h = m.samples
    pos = np.clip((np.asarray(pts)-origin)/m.step,0,np.array(m.t.shape[::-1])-1.000001)
    base = np.floor(pos).astype(int)
    frac = pos-base
    result = np.zeros(len(pos))
    for delta in np.ndindex(2,2,2):
        x,y,z = (base+delta).T
        result += (m.t if values is None else values)[z,y,x]*np.prod(np.where(delta,frac,1-frac),axis=1)
    return result

def generate(options,compare,target):
    data = compute(options)
    m = refine(data,target) if target is not None else solve(data)
    rows = [m]
    if compare==1:
        data.thickness = np.full_like(data.outer,options['lo'])
        rows.insert(0,solve(data))
    if compare==2:
        if data.p.shape!=4:
            raise ValueError('展开对照请选矩形截面圆环')
        if data.p.kind==7 and data.p.axis!=3:
            raise ValueError('条带对照请将双结构过渡设为沿 Z')
        if data.p.mode not in (0,3) or data.p.brushes:
            raise ValueError('展开对照使用均质或沿 Z 梯度，并清除局部点')
        del data
        strip = compute(dict(options,shape=6))
        strip.thickness *= m.factor
        rows.insert(0,solve(strip))
    for item in rows:
        from edges import shaded
        from precision import normals
        item.visual = normals(item) if hasattr(item,"trim") else shaded(item)
        arr = numpy_to_vtk(sample(item,vtk_to_numpy(item.visual.GetPoints().GetData())),deep=True)
        arr.SetName('design_mm')
        item.visual.GetPointData().SetScalars(arr)
        if item.alpha is not None:
            weights = sample(item,vtk_to_numpy(item.visual.GetPoints().GetData()),item.alpha)
            attr = numpy_to_vtk(weights,deep=True)
            attr.SetName('alpha')
            item.visual.GetPointData().AddArray(attr)
        if options.get("analyse"):
            from metrology import maps
            maps(item)
    return rows

def local_void(m,point,radius):
    field,origin,h = m.samples
    dist2 = 0
    for axis in range(3):
        q = origin[axis]+np.broadcast_to(m.step,(3,))[axis]*np.arange(field.shape[2-axis])-point[axis]
        dist2 = dist2 + (q*q).reshape([1 if j!=2-axis else -1 for j in range(3)])
    mask = (dist2<=radius**2)&m.inside
    return float((field[mask]>0).mean()) if mask.any() else None

def refine(d,target):
    """基于成品体积更新倍率，保留误差最小的有效解。"""
    base = d.thickness
    best = solve(d,target)
    if not best.is_volume:
        raise ValueError('初始反求结果未封闭，请提高采样精度')
    lower,upper = 0.,None
    candidate = best
    for attempt in range(1,9):
        if abs(best.pore-target)<=.001 or attempt==8:
            break
        if candidate.pore>target:
            lower = candidate.factor
        else:
            upper = candidate.factor
        factor = (lower+upper)*.5 if upper is not None else lower*1.15
        d.thickness = base*factor
        try:
            candidate = solve(d)
        except ValueError:
            break
        finally:
            d.thickness = base
        if not candidate.is_volume:
            break
        candidate.factor = factor
        if abs(candidate.pore-target)<abs(best.pore-target):
            best = candidate
    best.steps = attempt
    best.deviation = best.pore-target
    return best
