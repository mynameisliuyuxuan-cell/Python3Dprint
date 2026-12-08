"""STL geometry operations; millimetres, column vectors, Rx then Ry then Rz."""
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import trimesh
import vtk
import json
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

MAX_FACES = 2_000_000
MAX_COPIES = 100


def read_mesh(path):
    path = Path(path)
    mesh = trimesh.load(BytesIO(path.read_bytes()), file_type=path.suffix[1:],
                        force="mesh", process=True)
    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        raise ValueError("文件中没有可用的三角网格。")
    if not np.isfinite(mesh.vertices).all():
        raise ValueError("模型包含非有限坐标。")
    if len(mesh.faces) > MAX_FACES:
        raise ValueError("当前教学版最多处理 200 万个三角面，请先简化模型。")
    return mesh


def transformed(mesh, scale=(1, 1, 1), rotation=(0, 0, 0), translation=(0, 0, 0)):
    values = np.array([scale, rotation, translation], dtype=float)
    if not np.isfinite(values).all() or min(scale) <= 0:
        raise ValueError("缩放必须为正数，所有参数必须是有限数值。")
    center = mesh.bounds.mean(axis=0)
    shift = trimesh.transformations.translation_matrix
    rotate = trimesh.transformations.euler_matrix(*np.radians(rotation), axes="sxyz")
    stretch = np.diag([*scale, 1.0])
    matrix = shift(center + translation) @ rotate @ stretch @ shift(-center)
    output = mesh.copy()
    output.apply_transform(matrix)
    return output


def require_volume(mesh, name):
    if len(mesh.faces) == 0:
        raise ValueError(f"{name} 是空模型。")
    if not mesh.is_watertight:
        raise ValueError(f"{name} 未封闭，不能可靠判断内部；请修复孔洞或非流形边后再运算。")
    if not mesh.is_volume:
        raise ValueError(f"{name} 的面朝向或体积异常；请先修复法线与自交问题。")


def boolean(a, b, operation):
    require_volume(a, "A")
    require_volume(b, "B")
    functions = {"union": trimesh.boolean.union, "difference": trimesh.boolean.difference,
                 "intersection": trimesh.boolean.intersection}
    if operation not in functions:
        raise ValueError("不支持的布尔运算。")
    result = functions[operation]([a, b], engine="manifold", check_volume=True)
    if result is None:
        raise RuntimeError("几何引擎未返回结果。")
    if len(result.faces):
        require_volume(result, "运算结果")
    return result


def array_mesh(mesh, *, kind="grid", counts=(2, 1, 1), spacing=(40, 40, 40),
               number=8, radius=40, fuse=True):
    if kind == "grid":
        if any(int(n) != n or n < 1 for n in counts):
            raise ValueError("阵列数量必须是正整数。")
        total = int(np.prod(counts))
    elif kind == "circle":
        if int(number) != number or number < 1 or not np.isfinite(radius) or radius <= 0:
            raise ValueError("环形数量需为正整数，半径需大于零。")
        total = int(number)
    else:
        raise ValueError("不支持的阵列类型。")
    if total > MAX_COPIES or total * len(mesh.faces) > MAX_FACES:
        raise ValueError("阵列最多 100 份、总计 200 万个三角面，请减少数量。")
    if not np.isfinite(spacing).all():
        raise ValueError("间距必须是有限数值。")
    copies = []
    if kind == "grid":
        for z in range(counts[2]):
            for y in range(counts[1]):
                for x in range(counts[0]):
                    part = mesh.copy()
                    part.apply_translation(np.array([x, y, z]) * spacing)
                    copies.append(part)
    else:
        for index in range(total):
            theta = 360 * index / total
            part = transformed(mesh, rotation=(0, 0, theta),
                               translation=(radius * np.cos(np.radians(theta)),
                                            radius * np.sin(np.radians(theta)), 0))
            copies.append(part)
    if fuse and len(copies) > 1:
        require_volume(mesh, "阵列源模型")
        return trimesh.boolean.union(copies, engine="manifold", check_volume=True)
    return trimesh.util.concatenate(copies)


def to_vtk(mesh):
    points = vtk.vtkPoints()
    points.SetData(numpy_to_vtk(np.asarray(mesh.vertices, dtype=np.float64), deep=True))
    triangles = vtk.vtkCellArray()
    offsets = np.arange(len(mesh.faces)+1,dtype=np.int64)*3
    triangles.SetData(numpy_to_vtkIdTypeArray(offsets,deep=True),
                      numpy_to_vtkIdTypeArray(np.asarray(mesh.faces,dtype=np.int64).ravel(),deep=True))
    poly = vtk.vtkPolyData()
    poly.SetPoints(points)
    poly.SetPolys(triangles)
    return poly


def export_stl(mesh, path):
    if not len(mesh.faces):
        raise ValueError("空结果不能导出 STL。")
    path = Path(path)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix=".stl", delete=False) as file:
            temporary = Path(file.name)
            file.write(mesh.export(file_type="stl"))
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def describe(mesh):
    if not len(mesh.faces):
        return "空结果 · 没有可见实体"
    dimensions = " × ".join(f"{value:.2f}" for value in mesh.extents)
    solid = "封闭实体" if mesh.is_volume else "非有效实体（仅预览）"
    return f"{dimensions} mm\n{len(mesh.faces):,} 个三角面 · {solid}"


def save_project(path, sources, names, states, result=None, options=None):
    """Portable project, exact float64 vertices; no external model paths or pickle."""
    payload = {}
    for key, mesh in {**sources, 'result': result}.items():
        if mesh is not None:
            payload[key + '_vertices'] = np.asarray(mesh.vertices, dtype=np.float64)
            payload[key + '_faces'] = np.asarray(mesh.faces, dtype=np.int64)
    payload['metadata'] = np.array(json.dumps(dict(version=1, names=names, states=states,
                                                  options=options or {}), ensure_ascii=False))
    path, temporary = Path(path), None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix='.meshwork', delete=False) as file:
            temporary = Path(file.name)
            np.savez_compressed(file, **payload)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_project(path):
    with np.load(Path(path), allow_pickle=False) as data:
        meta = json.loads(str(data['metadata']))
        if meta.get('version') != 1:
            raise ValueError('不支持的工程版本。')
        meshes = {}
        for key in ('A', 'B', 'result'):
            if key + '_vertices' not in data:
                meshes[key] = None
                continue
            points, faces = data[key + '_vertices'], data[key + '_faces']
            if (points.ndim != 2 or points.shape[1] != 3 or faces.ndim != 2 or
                    faces.shape[1] != 3 or len(faces) > MAX_FACES or
                    not np.isfinite(points).all() or not np.issubdtype(faces.dtype, np.integer) or
                    (len(faces) and (faces.min() < 0 or faces.max() >= len(points)))):
                raise ValueError('工程包含无效的网格数据。')
            meshes[key] = trimesh.Trimesh(points, faces, process=False)
        for key in ('A', 'B'):
            state = meta['states'][key]
            values = np.array([state['scale'], state['rotation'], state['translation']], float)
            if values.shape != (3, 3) or not np.isfinite(values).all() or (values[0] <= 0).any():
                raise ValueError('工程包含无效的变换参数。')
    return meshes, meta
