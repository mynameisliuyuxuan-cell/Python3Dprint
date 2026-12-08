"""Original classroom test parts, generated locally in millimetres."""
from pathlib import Path
import sys
import json
import numpy as np
import trimesh as tm
sys.path.insert(0,r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint\1208')
import mesh_tools_1208 as g

ROOT = Path('practical_models_pack').resolve()
ROOT.mkdir(exist_ok=True)

def box(size, center):
    m=tm.creation.box(extents=size)
    m.apply_translation(center)
    return m

def cylinder(radius,height,center,axis='Z'):
    m=tm.creation.cylinder(radius=radius,height=height,sections=96)
    if axis=='Y':
        m.apply_transform(tm.transformations.rotation_matrix(np.pi/2,[1,0,0]))
    m.apply_translation(center)
    return m

def union(parts):
    return tm.boolean.union(parts,engine='manifold',check_volume=True)

records=[]
def case(name,a,b,operation,task):
    folder=ROOT/name
    folder.mkdir(exist_ok=True)
    result=g.boolean(a,b,operation)
    assert a.is_volume and b.is_volume and result.is_volume
    assert len(result.faces)>0
    if operation=='difference':
        assert 0<result.volume<a.volume
    elif operation=='union':
        assert result.volume>max(a.volume,b.volume)
    else:
        assert 0<result.volume<min(a.volume,b.volume)
    for filename,mesh in [('A_主体.stl',a),('B_加工工具.stl',b),('成品参考.stl',result)]:
        path=folder/filename
        g.export_stl(mesh,path)
        read=g.read_mesh(path)
        assert read.is_volume and abs(read.volume-mesh.volume)<max(.03,mesh.volume*1e-5)
    state=lambda:dict(scale=[1.,1.,1.],rotation=[0.,0.,0.],translation=[0.,0.,0.])
    index={'union':0,'difference':1,'intersection':3}[operation]
    g.save_project(folder/(name+'.meshwork'),{'A':a,'B':b},
        {'A':name+'主体','B':'已定位的加工工具'}, {'A':state(),'B':state()},result,
        dict(operation=index,result_title={'union':'并集','difference':'差集 A−B','intersection':'交集'}[operation],
             result_target='A',counts=[2,1,1],spacing=[5,5,5],number=6,radius=25,fuse=True,spacing_mode=0,array_kind=0))
    meshes,meta=g.read_project(folder/(name+'.meshwork'))
    assert meshes['result'].is_volume and meta['options']['operation']==index
    description=f'{name}\n操作：'+{'union':'并集','difference':'A−B','intersection':'交集'}[operation]
    description+='\n'+task+'\n\nA_主体.stl 和 B_加工工具.stl 坐标已配好，不需要再居中对齐。\n'
    description+='直接打开同名 .meshwork 工程即可修改 A/B，再计算；成品参考.stl 用于对照。\n'
    description+='B 若是多个孔组成的工具，变换会整体移动或缩放孔组。想重建孔距，可自行创建一个圆柱后使用阵列。\n'
    description+='模型为本项目原创测试几何，尺寸单位 mm，未做实物装配验证。\n'
    (folder/'测试说明.txt').write_text(description,encoding='utf-8-sig')
    records.append(dict(name=name,operation=operation,task=task,triangles=len(result.faces),volume_mm3=round(result.volume,3)))

# Angle bracket: wall holes along Y, base holes along Z.
bracket=union([box([60,36,5],[0,0,2.5]),box([60,5,36],[0,15.5,18])])
holes=union([cylinder(2.6,14,[x,-5,2.5]) for x in (-20,20)] +
            [cylinder(2.6,16,[x,15.5,24],axis='Y') for x in (-20,20)])
case('01_L形安装支架_打孔',bracket,holes,'difference',
     '测试孔组平移、孔径缩放、支架旋转后落地。成品包含底座和立面的四个安装孔。')

# Electronics enclosure: open shell with an outlet cut into its side wall.
outer=box([70,46,25],[0,0,12.5])
inner=box([64,40,25],[0,0,16])
shell=g.boolean(outer,inner,'difference')
port=box([16,12,9],[0,-22,11])
case('02_电子盒外壳_开接口',shell,port,'difference',
     '测试长方体接口开槽：改变 B 的 X 尺寸调整接口宽度，改变 Z 位置调整接口高度；也可旋转切刀。')

# Ring flange, then six holes on a pitch circle.
flange=g.boolean(cylinder(30,6,[0,0,3]),cylinder(10,12,[0,0,3]),'difference')
circle_holes=union([cylinder(2.5,14,[23*np.cos(t),23*np.sin(t),3])
                    for t in np.linspace(0,2*np.pi,6,endpoint=False)])
case('03_法兰盘_六孔环形阵列',flange,circle_holes,'difference',
     '测试环形孔组与交集：先用 A−B 得到六孔法兰；可切换交集观察实际被扣除的六根孔柱。')

# Cable clamp, top-opening cylindrical channel with fastening wings.
clip=union([box([42,22,4],[0,0,2]),box([20,22,15],[0,0,9.5])])
channel=union([cylinder(6,30,[0,0,14],axis='Y'),
               box([8,30,12],[0,0,21]),
               cylinder(2.2,12,[-16,0,2]),cylinder(2.2,12,[16,0,2])])
case('04_理线夹_圆槽与安装孔',clip,channel,'difference',
     '测试复合切刀开槽。沿 X/Y/Z 移动 B 可观察圆槽、开口和安装孔如何同时改变；测试等比例与非等比例尺寸。')

# Add a genuine triangular gusset to a bracket with a small volumetric overlap.
verts=np.array([[-2,-10,4],[-2,14,4],[-2,14,28],[2,-10,4],[2,14,4],[2,14,28]],float)
gusset=tm.Trimesh(verts,[[0,2,1],[3,4,5],[0,1,4],[0,4,3],
                       [1,2,5],[1,5,4],[2,0,3],[2,3,5]],process=True)
case('05_支架加筋_布尔并集',bracket,gusset,'union',
     '测试结构加筋：并集将三角加强筋融合到支架。移动 B 的 X 位置可改变筋的位置；融合后可对成品做矩形阵列。')

# Intersection used to trim a physical pipe saddle to a bounded segment.
pipe=g.boolean(cylinder(22,36,[0,0,18]),cylinder(16,44,[0,0,18]),'difference')
window=box([46,24,24],[0,12,12])
case('06_半圆管托_交集裁形',pipe,window,'intersection',
     '测试交集裁形：保留圆管与裁形框的共同部分，得到半圆管托。改变 B 的高度或位置观察裁切边界；差集则保留另一侧。')

(ROOT/'模型清单.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
(ROOT/'先看这里.txt').write_text(
    '实用模型测试包（本项目原创）\n\n在软件中按 Ctrl+Shift+O 打开任意子文件夹的 .meshwork 工程。\n'
    '每组含 A 主体、B 工具、参考成品、可编辑工程及测试说明。\n'
    '建议顺序：电子盒接口 → 安装支架打孔 → 六孔法兰 → 理线夹 → 加筋并集 → 管托交集。\n'
    '所有输入、参考成品均已通过实体检查，STL 导出后回读检查；工程已核对能读回。\n'
    '修改参数后请重新计算结果，原参考成品不随参数改变。\n',encoding='utf-8-sig')
print('Created and verified',len(records),'cases:',len(list(ROOT.rglob('*.stl'))),'STLs,',len(list(ROOT.rglob('*.meshwork'))),'projects')
