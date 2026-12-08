# P5 实际依赖清单

实测 Python：3.14.7 (tags/v3.14.7:823f032, Aug  5 2026, 10:51:32) [MSC v.1944 64 bit (AMD64)]。运行环境为 Windows 11 x64；没有升级原开发环境。

| 分发包 | 隔离构建环境实际版本 |
| --- | --- |
| PyQt6 | 6.12.0 |
| PyQt6-Qt6 | 6.12.0 |
| PyQt6-sip | 13.13.0 |
| vtk | 9.7.1 |
| numpy | 2.5.3 |
| trimesh | 5.1.0 |
| manifold3d | 3.5.5 |
| opencv-python | 5.0.0.93 |
| networkx | 3.7 |
| matplotlib | 3.11.2 |
| pillow | 12.3.0 |
| packaging | 26.4 |
| pyinstaller | 6.22.3 |
| pyinstaller-hooks-contrib | 2026.11 |

requirements.txt 是围绕最终工作台导入关系及回归测试整理的核心和必要传递依赖，不是开发机完整 pip freeze。精确版本锁定包括 Qt 子包；requirements-build.txt 单独固定构建工具及其传递依赖。完整安装元数据、许可文件来源见 build_dependency_inventory.json 与 environment_versions.json。

首次隔离测试中 3 项连通分量检查因未安装图引擎失败；确认原开发环境实际使用 NetworkX 3.7 后补齐，不改测试或算法。原失败记录 baseline_33_tests_initial.log 保留，最终 baseline_33_tests.log 为 33 项通过。初装解析到的 Qt/图像工具更新版本已收敛到开发核心基线；只在隔离环境操作。

## 可选与不分发项

- 外部 PrusaSlicer 本体不包含；实测外部版本 2.9.6，路径可自动探测或手动配置，通过 --help 输出验证版本。
- 基础 EXE 不含 torch、torchvision、transformers、DPT 权重、1124 人脸特征或 ONNX 模型。源码的 requirements-ai.txt 是可选环境方案，未在隔离构建环境安装或下载权重。
- DPT 保留原推理类及未使用权重的严格忽略规则，仅把个人缓存位置改为标准环境变量/本地快照。启动不会加载模型，生成时 local_files_only=True；灰度分支不依赖 AI。
- 系统微软雅黑由 WINDIR 定位，不复制或重新分发 Windows 字体；Qt 插件、VTK 及数值库动态库由 PyInstaller 原生 hooks 收集。
- 环境元数据中的构建工具和遗留非运行工具不等于全部进入 EXE；实际目录文件见候选包 manifest。

## 许可

自有代码经作者明确授权 GPL-3.0-or-later，LICENSE_SCOPE.md 区分第三方资源。安装包原版权与 license/notices 收集在 _internal/licenses，Qt 共享 DLL 保持原样。PyQt6 GPL、Qt、VTK、Manifold、OpenCV、NumPy、图标等实际组件的许可说明见 THIRD_PARTY_NOTICES.md。

Prusa AGPL 与 DPT 模型许可进行了检查，但不把这些外部程序/权重一起分发。公开分发前仍须落实 GPL/LGPL 对应源码供给和来源不完整素材的权利核验；本阶段不是正式发布。
