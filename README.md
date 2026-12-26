<p align="left"><img src="assets/brand/layerlab.svg" width="64" alt="LayerLab 层叠线稿标志"></p>

# 层构 LayerLab

本分支已统一模型、周期与梯度工作区。新增可选人脸锁、备用密码及离线二维码分享。详见 [操作与实测说明](docs/security-share.md)。

Python 与 3D 打印课程期末项目。将 STL 加工、图片浮雕、外部切片与真实路径预览放在同一个 PyQt6 桌面工作台中。

当前交付目标 **1.0-course / Windows x64 基础版**。本分支为本地候选验收，不代表已创建正式 Release；下载入口须等作者验收后另行发布。

![实际 Windows 软件：安装板布尔加工](docs/release_v1/P5/packaged_full/boolean.png)

**统一工作区源码候选：** 模型与切片、周期多孔、梯度多孔现在可在一个主窗口内切换。下面展示的是旧 Windows 稳定包，**不是新版截图或安装包**。见 [改版说明与回滚](docs/unified-workspace.md)。

## 功能范围

- 导入、导出 STL，工程保存与回读；保留毫米坐标和原始文件。
- 精确位置、旋转、比例及目标尺寸；矩形/环形阵列，撤销与重做。
- 主体 A、工具 B 的并集、A−B / B−A 差集、交集；预览与应用分开。
- 六套真实模型示例，作为模板打开，修改后另存；最近 10 个工程和用户偏好。
- 图片灰度高度图转封闭浮雕，支持单色、地形渐变、蓝橙渐变，配色栏位于浮雕页顶部；预置 10 份课程素材。普通照片明暗不等于真实深度。
- 使用独立安装的 PrusaSlicer 生成真实切片，按层、按路径播放；修改后旧路径失效。
- 照片 DPT 深度估计是**源码版可选功能**，基础 EXE 不含 Torch、Transformers 或权重。

![实际打包软件：双列内置示例库](docs/release_v1/P5/packaged_full/example_library.png)

## Windows 基础版

验收通过的本地产物位于 `../dist/LayerLab/`，候选归档位于 `release/LayerLab-v1.0-course-Porous-Windows-x64.zip`。这些生成文件不进入 Git 普通历史，当前未发布到 GitHub Release。

1. 完整解压目录，运行 `LayerLab.exe`；必须保留旁边的 `_internal`。
2. 普通 STL 加工、工程读写、灰度浮雕不要求安装 Python 或 DPT。
3. 需要切片时安装自己的 PrusaSlicer，在“文件 → 外部依赖设置”确认路径与版本。当前基线为 2.9.6。
4. 图片浮雕页可打开“浮雕素材库”；Face 深度图是预计算图片，不需要现场 AI 推理。

EXE 未签名；请从作者提供的可信候选包使用，并核对随附 SHA-256。没有干净 Windows 虚拟机验证，不声称已覆盖所有显卡、驱动或系统版本。

## 从源码启动

实测：CPython **3.14.7 x64**、PyQt6/Qt **6.12.0**、VTK **9.7.1**、NumPy **2.5.3**、trimesh **5.1.0**、Manifold **3.5.5**、OpenCV **5.0.0.93**、NetworkX **3.7**。`requirements.txt` 锁定最终工作台及必要传递依赖，不是整个开发环境的 pip freeze。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

保留旧入口：`python 1208/model_editor_1208.py`。也可以在其他工作目录通过带引号的绝对路径启动根 `main.py`；程序资源按文件位置定位。pyproject.toml 记录项目元数据和依赖，当前交付方式是源码目录运行与 Windows onedir，不提供 pip wheel 安装承诺。

### 可选照片深度

使用已有合适的源码 AI 环境，或单独建立环境后安装 `requirements-ai.txt`。软件只从本地读取 `Intel/dpt-large`，不自动下载。

模型位置支持 `HF_HUB_CACHE`、`HF_HOME`、默认 Hugging Face 缓存或“外部依赖设置”手动选择已有快照/缓存。`LAYERLAB_DPT_MODEL` 可明确指定本地快照。没有权重或依赖时，照片深度会明确提示不可用，普通 STL 和灰度浮雕继续运行。P5 未在新隔离环境重做 DPT 推理，已有课程推理记录不等同于基础包功能。

### 切片器

程序检查常见安装位置和 PATH，也可手动选中控制台 EXE；通过实际 `--help` 输出识别 PrusaSlicer 版本。`LAYERLAB_PRUSA_EXE` 可显式覆盖路径。没有切片器时禁用相应计算，不产生伪造路径；PrusaSlicer 本体不随包提供。

本项目的 G-code 基于课程虚拟打印机配置，仅用于预览，不应直接发送实际打印机。

## 六套示例

| 工程 | 实际用途 |
| --- | --- |
| L 形安装支架 | 安装孔与多个工具的差集 |
| 电子盒外壳 | 开接口、内壁及贯通观察 |
| 六孔法兰盘 | 环形阵列与多孔加工 |
| 理线夹 | 圆槽与安装孔组合 |
| 加筋支架 | 加强筋布尔并集 |
| 半圆管托 | 交集裁形 |

原件在 `1208/samples/实用测试模型/`。内置缩略图由实际 VTK 模型渲染生成；图库随窗口宽度采用一、二、三列，保留键盘与焦点提示。

## 架构

```mermaid
flowchart LR
    UI[PyQt6 工作台] --> VTK[VTK 视窗与拾取]
    UI --> Project[工程 / 偏好 / 模板]
    UI --> Mesh[trimesh 网格处理]
    Mesh --> Manifold[Manifold 布尔]
    UI --> Image[OpenCV 灰度浮雕]
    Image -.源码可选.-> DPT[本地 DPT]
    UI --> Prusa[外部 PrusaSlicer]
    Prusa --> Paths[真实路径解析与分层播放]
    Paths --> VTK
```

几何内核位于 `1208/mesh_tools_1208.py`，工作台在 `workbench_1208.py`，会话体验扩展在 `experience_1208.py`，显示策略在 `viewport_style_1208.py`。Prusa 桥接保留于 `1027/`，灰度浮雕于 `1117/`。历史课程脚本仍保留，未声称所有历史实验均进入 EXE。

## 重复构建

```powershell
.\packaging\build.ps1 -Python "你的 Python 3.14 路径\python.exe"
.\.venv-build\Scripts\python.exe packaging\validate_candidate.py
```

脚本创建独立 `.venv-build`，不会向开发环境安装构建工具。PyInstaller **6.22.3**，使用 **onedir**；收集 Qt 插件、VTK DLL、QSS、图标、六工程和素材。`_internal/app` 保留实际运行的 Python 源码，方便许可核查和重建。构建、验收及归档目录均被 Git 忽略。

## 课程发展

| 阶段 | 内容 |
| --- | --- |
| 0929 | 图片深度、网格生成与 STL |
| 1013 | 切片及逐步堆叠动画 |
| 1020 | 内部填充与不同结构 |
| 1027 | 悬垂支撑、姿态与 Prusa 对照 |
| 1110 | PyQt 工作台与模型切换 |
| 1117 | 图片浮雕、路径预览及地形素材 |
| 1124 | OpenCV 人脸与二维码独立实验 |
| 1208 / release_v1 | 布尔、变换、阵列及 P1–P5 产品化 |
| 1215 / 1222 | 周期结构、梯度壁厚、局部加强与双结构过渡 |

### 多孔结构工作流

顶部「多孔结构」可打开两个设计窗口。周期设计可对照 P、G、D 的柱状与薄壁实体，也可探索旋节型和镂空结构。梯度设计提供径向与线性变化、局部画笔、圆环映射和双结构过渡。试用「双结构过渡」可观察 P 到 G 的连续变化，颜色表示混合权重。

选择主体 A、工具 B 或加工结果，点击「读取外形」重新生成。外形按实验算法居中，回传后如需配合原件，请核对位置。选择「送回工作台」可将封闭实体用作新输入或进入切片设置。剖切只影响显示，回传完整实体。关闭窗口前请导出或回传结果，实验参数不写入工程。

## 验收与限制

- 原 33 项测试在隔离环境复验；浮雕 UI 修复后增加 3 项，共 36 项通过，见 [修复记录](docs/release_v1/P5/hotfix_relief/README.md)。结果和过程日志见 [P5 回归报告](docs/release_v1/P5/P5_REGRESSION_REPORT.md)。
- EXE 复制到项目外中文/空格目录，清理 Python/AI 环境路径后验收；不是仅在开发工作目录双击。
- 核查真实布尔、STL、工程读写、六模板、材质资源、灰度浮雕；有 Prusa 时验证 27 层 / 6,325 段及播放，缺少时验证降级。
- 未获得干净 Windows 虚拟机，未做实机打印；没有宣称所有机器独立部署已认证。
- 网格处理最多 200 万面、阵列最多 100 份，属于课程工具，不是完整参数化 CAD。
- 有关三方对应源码供给与素材来源的正式公开分发检查仍须在发布前落实。

详见 [打包报告](docs/release_v1/P5/P5_PACKAGING_REPORT.md)、[依赖清单](docs/release_v1/P5/P5_DEPENDENCY_MANIFEST.md)及[隐私审查](docs/release_v1/P5/P5_PRIVACY_REVIEW.md)。

## 许可与素材

LayerLab 自有源代码按 **GPL-3.0-or-later** 授权，作者刘雨轩；范围见 [LICENSE_SCOPE.md](LICENSE_SCOPE.md)。这不是将第三方许可证当成整个项目许可证。

各组件、历史下载模型和图片保持各自许可，见 [第三方声明](THIRD_PARTY_NOTICES.md)。地形与 Face 素材由作者明确同意课程内置，来源与公开再分发待核验项见 [素材说明](1208/assets/materials/NOTICE.md)。私有人脸特征、录入数据和凭据不进入基础包。当前不推送、不合并 main、不创建正式 Release。
