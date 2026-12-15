"""Local surface CVT approximation. Sites stay on the input surface and rim."""
import numpy as np
import vtk


def topology(f):
    edges = np.concatenate((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]))
    key = np.sort(edges,axis=1)
    ids = key[:,0].astype(np.int64)*(int(f.max())+1)+key[:,1]
    order = ids.argsort()
    keys = ids[order]
    unique,start,count = np.unique(keys,return_index=True,return_counts=True)
    first = order[start[count==2]]
    second = order[start[count==2]+1]
    rim = key[order[start[count==1]]]
    return edges,first,second,rim,unique


def stats(x,f):
    e,i,j,rim,_ = topology(f)
    inside = np.ones(len(x),bool)
    inside[rim.ravel()] = False
    deg = np.bincount(f.ravel(),minlength=len(x))
    deg = deg[inside & (deg>0)]
    c = x[f].mean(axis=1)
    select = inside[e[i]].any(axis=1)
    d = np.linalg.norm(c[i[select]%len(f)]-c[j[select]%len(f)],axis=1)
    if not len(d) or not len(deg):
        raise ValueError('无完整内部网孔，请提高网格密度')
    return int((deg==6).sum()),len(deg),float(d.std()/d.mean())


def flip(x,f,regular):
    e,i,j,_,keys = topology(f)
    n = len(f)
    opp = f[:,[2,0,1]].T.ravel()
    a,b = e[i].T
    c,d = opp[i],opp[j]
    def sq(u):
        return (u*u).sum(axis=1)
    def cot(u,v):
        return (u*v).sum(axis=1)/np.maximum(np.linalg.norm(np.cross(u,v),axis=1),1e-14)
    cotan = cot(x[a]-x[c],x[b]-x[c])+cot(x[a]-x[d],x[b]-x[d])
    degree = np.bincount(f.ravel(),minlength=len(x))
    benefit = degree[a]+degree[b]-degree[c]-degree[d]-2
    score = benefit-.35*cotan if regular else -cotan
    normal = np.cross(x[b]-x[a],x[c]-x[a])
    valid = (score>1e-5)&(c!=d)&(e[j,0]==b)
    if regular:
        valid &= (benefit>0)&(sq(x[c]-x[d])<1.8*sq(x[a]-x[b]))
    for u,v,w in ((b,a,d),(c,d,b),(d,c,a)):
        new = np.cross(x[v]-x[u],x[w]-x[u])
        valid &= (new*normal).sum(axis=1)>.45*np.sqrt(sq(new)*sq(normal))
    used = set()
    present = set(keys.tolist())
    max_index = f.max()
    changes = 0
    for k in np.flatnonzero(valid)[np.argsort(-score[valid])]:
        u,v,p,q = int(a[k]),int(b[k]),int(c[k]),int(d[k])
        if used.intersection((u,v,p,q)):
            continue
        if min(p,q)*(int(max_index)+1)+max(p,q) in present:
            continue
        f[i[k]%n] = p,q,v
        f[j[k]%n] = q,p,u
        used.update((u,v,p,q))
        changes += 1
    return changes


def projector(data):
    locator = vtk.vtkStaticCellLocator()
    locator.SetDataSet(data)
    locator.BuildLocator()
    cell = vtk.vtkGenericCell()
    cid,sub,dist = vtk.reference(0),vtk.reference(0),vtk.reference(0.)
    def project(pos):
        out = [0.]*3
        locator.FindClosestPoint(pos,out,cell,cid,sub,dist)
        return out
    return project


def relax(mesh,x,f,iterations,stop):
    x = x.astype(float)
    f = f.copy()
    project = projector(mesh)
    boundary = vtk.vtkFeatureEdges()
    boundary.SetInputData(mesh)
    boundary.FeatureEdgesOff()
    boundary.ManifoldEdgesOff()
    boundary.NonManifoldEdgesOff()
    boundary.BoundaryEdgesOn()
    boundary.Update()
    rim_project = projector(boundary.GetOutput()) if boundary.GetOutput().GetNumberOfCells() else project
    _,_,_,rim,_ = topology(f)
    border = np.unique(rim)
    for step in range(iterations):
        if stop and stop.is_set():
            raise ValueError('已取消')
        regular = step>=iterations*0.70
        flip(x,f,regular)
        p = x[f]
        a,b,c = p.transpose(1,0,2)
        u,v = b-a,c-a
        normal = np.cross(u,v)
        def norm2(t):
            return (t*t).sum(axis=1,keepdims=True)
        # Circumcentric dual in each triangle; fall back on the barycenter for obtuse triangles.
        center = a+(norm2(u)*np.cross(v,normal)+norm2(v)*np.cross(normal,u))/(2*np.maximum(norm2(normal),1e-24))
        obtuse = ((u*v).sum(1)<=0)|((u*(u-v)).sum(1)<=0)|((v*(v-u)).sum(1)<=0)
        center[obtuse] = p[obtuse].mean(axis=1)
        total = np.zeros_like(x)
        weight = np.zeros((len(x),1))
        for k in range(3):
            for offset in (1,2):
                pt = p[:,k]
                mid = (pt+p[:,(k+offset)%3])*.5
                area = np.linalg.norm(np.cross(mid-pt,center-pt),axis=1)[:,None]
                np.add.at(total,f[:,k],area*(pt+mid+center)/3)
                np.add.at(weight,f[:,k],area)
        dest = np.divide(total,weight,out=x.copy(),where=weight>0)
        if regular:
            ids = f.ravel()
            accum = np.zeros_like(x)
            np.add.at(accum,ids,x[np.roll(f,1,axis=1).ravel()])
            dest = .3*dest+.7*accum/np.maximum(1,np.bincount(ids,minlength=len(x)))[:,None]
        if len(border):
            accum = np.zeros_like(x)
            np.add.at(accum,rim.ravel(),x[rim[:,::-1].ravel()])
            avg = accum[border]/np.bincount(rim.ravel(),minlength=len(x))[border,None]
            dest[border] = .5*(avg+x[border])
        trial = x+.85*(dest-x)
        nxt = np.array([project(q) for q in trial])
        if len(border):
            nxt[border] = [rim_project(q) for q in trial[border]]
        for _ in range(5):
            aa,bb,cc = nxt[f].transpose(1,0,2)
            bad = (np.cross(bb-aa,cc-aa)*normal).sum(1)<=0
            if not bad.any():
                break
            nxt[f[bad]] = x[f[bad]]
        else:
            break
        x = nxt
    return x,f
