from pathlib import Path
import json,hashlib,sys,shutil
ROOT=Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint');out=ROOT/'docs/release_v1/P3'
checks=[]
for path in sorted((out/'before').glob('0*.json')):
    before=json.loads(path.read_text());after=json.loads((out/'after'/path.name).read_text())
    keys=['vertices_sha','faces_sha','bounds','volume','faces','export_volume','export_sha','viewport','camera']
    for key in keys:assert before[key]==after[key],(path.name,key,before[key],after[key])
    assert after['display_geometry_identical']
    checks.append(dict(name=before['name'],faces=before['faces'],identical=keys,display_geometry_identical=True))
a=json.loads((out/'before/interaction.json').read_text());b=json.loads((out/'after/interaction.json').read_text())
assert a['screens']==b['screens'], [(k,a['screens'][k],b['screens'][k]) for k in a['screens'] if a['screens'][k]!=b['screens'][k]]
assert a['pipeline']==b['pipeline'] and a['relief_polys']==b['relief_polys']==159996
protected=['1208/mesh_tools_1208.py','1117/image_relief.py','1117/image_relief_viewer.py','1110/model_viewer.py','1027/prusa_support_bridge.py']
hashes={k.replace('\\','/'):v for k,v in json.loads((ROOT/'docs/release_v1/P1/source_sha256.json').read_text()).items()}
for name in protected:assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==hashes[name]
(out/'geometry_consistency.json').write_text(json.dumps(dict(models=checks,window_camera_checks=a['screens'],pipeline=b['pipeline'],protected_unchanged=protected),indent=2),encoding='utf-8')
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QImage,QPainter,QColor,QFont
from PyQt6.QtCore import Qt,QRect
app=QApplication([])
compare=out/'comparison';compare.mkdir(exist_ok=True)
for path in sorted((out/'before').glob('*.png')):
    after=out/'after'/path.name
    if not after.exists():continue
    x,y=QImage(str(path)),QImage(str(after));assert x.size()==y.size(),path.name
    image=QImage(x.width()*2,x.height(),QImage.Format.Format_RGB32);image.fill(QColor('#15181D'))
    p=QPainter(image);p.drawImage(0,0,x);p.drawImage(x.width(),0,y);p.end();image.save(str(compare/path.name))
models=[('01_plate','安装板打孔'),('02_bracket','L 形安装支架'),('03_flange','六孔法兰盘'),('04_shell','电子盒外壳'),('05_relief','图片浮雕 / STL'),('06_dense','高面数 STL · 327,680 面'),('07_paths','实际打印路径 · 27 层 / 6,325 段')]
overview=QImage(1200,70+len(models)*490,QImage.Format.Format_RGB32);overview.fill(QColor('#15181D'))
p=QPainter(overview);p.setFont(QFont('Microsoft YaHei UI',14));p.setPen(QColor('#E6EBF0'))
p.drawText(20,35,'LayerLab P3 · 改造前');p.drawText(620,35,'改造后 · 真实 VTK framebuffer')
for i,(name,title) in enumerate(models):
    y=70+i*490;p.setPen(QColor('#BDC8D3'));p.drawText(20,y+24,title)
    for col,side in enumerate(('before','after')):
        image=QImage(str(out/side/(name+'.png')))
        image=image.scaled(580,450,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
        p.drawImage(col*600+10+(580-image.width())//2,y+35,image)
p.end();overview.save(str(compare/'P3_OVERVIEW.png'))
# Link only to actual evidence. Do not infer dedicated VRAM from whole-device values.
performance='| 模型 | 改造前 无AA中位数 ms | 改造后 FXAA中位数 ms | 改造后 FXAA P95 ms |\n|---|---:|---:|---:|\n'
for name,title in models[:-1]:
    v=json.loads((out/'before'/(name+'.json')).read_text());w=json.loads((out/'after'/(name+'.json')).read_text())
    performance+=f"| {title} | {v['performance']['none']['median_ms']:.2f} | {w['performance']['FXAA']['median_ms']:.2f} | {w['performance']['FXAA']['p95_ms']:.2f} |\n"
report=f'''# P3 渲染性能报告

环境：VTK {b['vtk']}，NVIDIA GeForce RTX 4070 Laptop GPU；OpenGL 4.5 NVIDIA 566.24。完整能力列表见 after/hardware.txt。未更新驱动或增加渲染依赖。

## 测量方法与边界

六个模型同一窗口、正交相机和对象显示状态；before 原图在 P3 接入前采集。每种 AA 模式预热 3 帧，8 次 Render() 墙钟时间，记录中位数与 P95。这是提交帧耗时，并非 GPU 独立耗时或持续交互 FPS。原始数据在各模型 JSON 和 capture_after.log。采样规模小，不能据此宣称性能加速。

{performance}

安装板额外执行固定 2° 步长相机旋转，预热 5 帧后测量 40 帧；Render()+WaitForCompletion() 等待 GPU 完成。改造前中位数 {a['orbit']['median_ms']:.2f} ms / P95 {a['orbit']['p95_ms']:.2f} ms；改造后 {b['orbit']['median_ms']:.2f} / {b['orbit']['p95_ms']:.2f} ms。全部逐帧值见 interaction.json；本机测试未发现明显交互性能退化。不等同于低配显卡或长时间压力测试。

## 抗锯齿决策

分别请求关闭、FXAA、4x MSAA；after/aa_none.png、aa_FXAA.png、aa_MSAA4.png 为同一安装板实际帧。MSAA4 记录的是请求采样数，Qt 已创建的 OpenGL 上下文不能据此保证实际拥有 4x 采样；不将该值标为硬件实测采样数。最终采用 FXAA、MSAA=0，保留既有深度剥离参数和线框防共面方案。没有引入 SSAO、HDR 或透明实体叠加，避免答辩环境风险。

## 显存

nvidia-smi 可读整机显存，改造前该次快照 {a['gpu_snapshot']}，改造后 {b['gpu_snapshot']}。后台程序会变化，这些数值不能相减推算本程序显存。Windows 驱动返回各进程 used_gpu_memory=[N/A]，单进程显存对比未能完成。原始返回保存在 interaction.json；未以 CPU 网格大小替代显存。
'''
(out/'P3_PERFORMANCE_REPORT.md').write_text(report,encoding='utf-8')
(out/'P3_REGRESSION_REPORT.md').write_text('''# P3 功能与几何回归

基线：release/v1.0-course / 9bc32a2。仅 1208 展示层新增一个模块、两个接入点；无业务几何或历史课程源码修改。

- 全部 17 项既有测试通过，见 baseline_tests.log。
- 安装板、L 支架、法兰盘、电子盒、浮雕 STL、高面数 STL：顶点/面索引 SHA-256、包围盒、尺寸、体积与 STL 字节哈希完全一致；导出回读体积一致。另逐点逐面断言优化后显示 mapper 数据等于业务网格，见 geometry_consistency.json。
- 四种标准相机方向均真实执行 vtkCellPicker 命中主体 A；工具 B 保持线框，选中包围框保留。相机操作前后业务网格哈希一致，见 interaction.json。
- 实际软件安装板差集 → 原 save_mesh 导出 → 回读封闭 STL → 原 PrusaSlicer 切片 → 定位第 13 层 → 播放和暂停，结果仍为 27 层 / 6,325 段。导出对话框以测试替身提供文件名，几何导出与切片执行的是原软件逻辑。
- 本地灰度图通过实际 generate_relief / finish_relief 生成 159,996 面浮雕；显示“未生成”提示与完成状态均经断言。
- 原有四类路径 actor 的颜色和 LightingOff 保留，色块直接取真实 actor 颜色；统计来自 layers / layer_ends，无示例数值。
- 主体/工具/结果状态及所有 UI 截图在计时器刷新后采集；before UI 使用相同当前源码但跳过唯一 P3 安装入口，两个新增接入点在此模式为无操作。此对照用于展示 P2 与 P3 差异；六类原始渲染图另外保留了修改前实采基线。
- UI、路径、浮雕及四视角截图均验证窗口、视窗尺寸和完整相机参数完全相等。完整软件窗口图为 Qt 原生窗口截图与同位置真实 VTK framebuffer 合成，解决原生 OpenGL 子窗口截取；未修饰模型或光照。comparison 仅并排或等比缩小原始图。
- 保护文件 SHA-256 相对 P1 保持一致：几何、浮雕生成、图片查看器、原始模型查看器与 Prusa 桥接。17 项涵盖变换、布尔、阵列、工程格式、历史撤销、数值控件、过期任务丢弃和切片转交；完整链路另有真实运行记录。

## 交付边界

未新测 DPT 照片推理、人脸/二维码和实际打印机；不把历史验收混作本阶段重测。方向导航继续使用原生 VTK 轴向导航器，没有替换为概念图中的立方体。没有新增尺寸标注。未引入透明实体渲染，故没有宣称完成新增透明算法的验收。单进程显存无法取得，见性能报告。

本阶段完成独立提交后停止；不执行 P4，不合并 main，不推送 GitHub。
''',encoding='utf-8')
(out/'P3_RENDERING_CHANGELOG.md').write_text('''# P3 渲染改造记录

## 渲染基线审查

现有 QVTKRenderWindowInteractor + vtkOpenGLRenderer、正交 Camera；加工 A/B/result 三 Actor 与继承的浮雕/切片源 Actor 分离。原本使用默认头灯、Flat 插值、MSAA=0、深度剥离开关；工具通过 vtkPolyDataSilhouette 和线偏移避免共面填充闪烁；选中框为 vtkOutlineFilter；路径四角色关闭光照。已有 vtkOrientationMarkerWidget / vtkCameraOrientationWidget，以及四标准视图、鼠标旋转/缩放/平移、F 适应视图。

## 实际修改

- viewport_style_1208.py 集中管理三盏中性相机灯、主体灰/工具蓝/结果低饱和绿、低镜面材质、背景、网格和 FXAA。相机灯随观察方向变换，原模型不动。
- 工业平面继续使用 Flat 插值，不计算或修改法线，不平滑、细分或复制重建业务网格；实体顶面、侧面与孔壁依靠光照区分。
- 原 220×220 mm 平台和 10 mm 网格几何保持；仅独立显示副本的 cell 颜色将 50 mm 主网格提亮。没有重合叠加线造成闪烁。
- 保留 B 工具剪影、线框与偏移；线框关闭光照，选中包围框略提高对比。没有用模型位移掩盖共面问题。
- 浮雕源保留原有配色/高度 LUT，只调整低镜面光照；路径始终独立无光照，保持原四类颜色语义。
- 面板提亮到 #252B33、次文字 #BDC8D3；对象列表使用线稿角色图标、真实状态提示并匹配行高；精确变换堆栈按内容收缩、表单向上对齐。
- 并集、差集、交集增加具有正确集合含义的小图标，保留方向文字和原信号。
- 打印预览从 actor 读取实际颜色作色块，补充当前层、实际 Z、本层厚度和总段数。
- 图片尚未生成时明确说明原模型仍保留；空视窗有 LayerLab 中文操作引导，非虚构按钮。原有右侧打开/导入/示例入口保留。

final_ui_1208.py 末尾安装展示控制器，workbench_1208.update_visibility 末尾调用显示策略；其他算法、项目格式、相机交互和历史课程不改。每阶段独立提交，工作分支保持 release/v1.0-course。

## 视觉方向及工具边界

用于课程加工和打印辅助；克制、精确、可读；材质借鉴哑光工程塑料和金属；颜色只强调对象角色及真实路径；LayerLab 层叠图标延续原品牌。沿用已安装 Unslop 的小幅精修原则并适配 Qt。没有声称运行本机未装的 Impeccable/UI/UX Pro Max。集合/角色图标为项目自绘 SVG，原有 Lucide 图标及其许可不变；未下载网页前端或大型依赖。
''',encoding='utf-8')
for name in ('p3_capture.py','p3_interaction.py'):
    source=Path(__file__).parent/name
    if source.resolve() != (out/name).resolve(): shutil.copyfile(source,out/name)
report=out/'P3_REGRESSION_REPORT.md'
text=report.read_text(encoding='utf-8')
text+='\n\n## 窗口与 DPI 实测\n\nDPR 1.25、1.5、2.0 均运行原 P2 UI 检查脚本，三属性页、数字单位、焦点与底部主要按钮矩形均通过，并再次生成 27 层 / 6,325 段。请求尺寸为 1024×720、1280×860、1600×900；DPR 2 的后两种实际尺寸受屏幕限制为 1280×785、1282×785。见 ui_pipeline_125.log、ui_pipeline_150.log、ui_pipeline_200.log。未声称验证其他显卡和字体。\n'
report.write_text(text,encoding='utf-8')
print('Verified: 6 identical geometry/export pairs, matching full-window cameras, actual pipeline, protected core hashes; comparisons and reports written.',flush=True)
