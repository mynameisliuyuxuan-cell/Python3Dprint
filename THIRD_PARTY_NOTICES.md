# Third-party notices / 第三方许可说明

LayerLab 自有代码采用 GPL-3.0-or-later，作者授权见 LICENSE_SCOPE.md。第三方组件不因此改变许可。

| 组件 | 实际使用与许可依据 | 本候选包 |
| --- | --- | --- |
| PyQt6 6.12.0 / sip | GPL v3 版本；不是 LGPL，未使用商业授权。https://www.riverbankcomputing.com/software | 包含；项目 GPL 授权经作者同意 |
| Qt 6.12.0 | 随 PyQt6 Qt6 wheel 分发，依据组件的 LGPL/GPL 等原文；共享 DLL 保持可替换 | 包含所需插件与 DLL，不含系统字体 |
| VTK 9.7.1 | BSD-style，具体以安装包版权原文为准。https://vtk.org/about/ | 包含 |
| NumPy / trimesh / Pillow / matplotlib | 分别保留 BSD、MIT、HPND/相关 PIL 许可和 matplotlib/第三方原文 | 包含 |
| Manifold | Apache-2.0，具体原文随安装包 | 包含 |
| OpenCV wheel | Apache-2.0 及其二进制第三方 notices | 包含 |
| Lucide 图标 | 原 ISC/Feather 相关许可见 1208/icons/lucide/LICENSE | 包含 |
| PrusaSlicer | AGPL-3.0，上游 https://github.com/prusa3d/PrusaSlicer/blob/master/LICENSE | 不包含，只调用用户独立安装的程序 |
| Intel/dpt-large | 模型卡 Apache-2.0：https://huggingface.co/Intel/dpt-large | 不含模型及 torch/transformers；仅源码可选 |
| PyInstaller | GPL + bootloader exception，https://pyinstaller.org/en/stable/license.html | 仅构建工具/bootloader；不改变应用及依赖义务 |
| 课程图片/地形/模型 | 见素材 NOTICE 和既有来源；不自动改为 GPL | 六套自建工程、浮雕素材及下述折纸猫，不含私有人脸特征 |

打包时从隔离环境实际安装文件收集原版权、许可证和 notices 至 _internal/licenses；manifest.json 记录版本与文件。该清单不能替代各组件许可证正文。Qt/VTK 等可能还包含自身第三方代码，应保留随 wheel 提供的 notices。

## 对应源码与正式分发

本候选目录的 _internal/app 保留最终应用实际 Python 源码、样例和重建脚本；课程完整历史源码另随 Source.zip/仓库提供。GPL/LGPL 组件的对应源码供给义务仍需在正式公开分发前落实，不能只把第三方网址当成已完成全部供给义务；本轮只生成本地验收候选包，不发布二进制或创建 Release。正式分发应按许可证要求同时安排匹配版本的第三方源码可获得方式、保留修改与替换共享库的能力。

素材授权仅代表作者同意课程内置，不替代第三方来源权利。来源不完整的地图/图片应在正式公开分发前继续核验；详见 1208/assets/materials/NOTICE.md。

多孔结构使用 psutil 7.2.2（BSD-3-Clause，随包保留许可）。折纸猫 1027/ORIGAMI_Chat_Free.obj 沿用课程实验素材，未确认再分发许可，仅供本地课程验证，公开发布前须核实授权或替换。

本机课堂验证版增加 zxing-cpp 3.1.1（随附 licenses 中的许可），使用已有的 YuNet、SFace、106 点关键点 ONNX 文件。模型沿用 1124 实验素材，不作为自有代码授权。未经独立许可核实请勿公开分发。
