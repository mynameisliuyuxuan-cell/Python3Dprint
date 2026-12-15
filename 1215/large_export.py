import numpy as np
import shutil
import struct

def write(m,path):
    record = np.dtype([('normal','<f4',3),('points','<f4',(3,3)),('attr','<u2')])
    if shutil.disk_usage(path.parent).free < 50*len(m.faces)+1048576:
        raise ValueError('剩余空间不足')
    with path.open('xb+') as file:
        file.write(struct.pack('<80sI',b'TPMS 1215',len(m.faces)))
        for j in range(0,len(m.faces),100000):
            pts = m.vertices[m.faces[j:j+100000]]
            data = np.zeros(len(pts),dtype=record)
            data['points'] = pts
            normal = np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0])
            data['normal'] = normal/np.linalg.norm(normal,axis=1)[:,None]
            file.write(data.tobytes())
        file.seek(84)
        for j in range(0,len(m.faces),100000):
            pts = m.vertices[m.faces[j:j+100000]]
            read = np.frombuffer(file.read(record.itemsize*len(pts)),dtype=record)
            if not np.array_equal(pts,read['points']):
                raise ValueError('STL 回读坐标不一致')
