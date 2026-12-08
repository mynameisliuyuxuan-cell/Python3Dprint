# P5 回归报告

- 独立无 AI 环境最终执行全部 33 项：通过。初次缺 NetworkX 的 3 项失败已补依赖解决，保留初始日志，不以删除测试或改核心应付。
- 实际冻结 EXE 的 full / no_prusa 两条验收：通过；均非原工程工作目录，Python/AI/PATH 已清理，frozen=true。
- 全链路真实原软件实现：安装板布尔 → 原 save_mesh 导出 → STL 回读 → 工程保存回读 → 本机 PrusaSlicer 2.9.6 → 27 层 / 6,325 段 → 层号定位及播放暂停。
- STL 导出字节与 P4 基线一致；mesh_tools、原模型查看器和图片查看器字节与原基线一致。1027 桥接只改程序路径选择，1117 浮雕只改模型缓存位置；没有重写算法。
- 六模板原文件哈希不变；10 素材可解码，素材库实际选中 face_depth.png 并进入灰度模式。
- 没有 Torch/Transformers 仍可启动和生成 159,996 面灰度浮雕；冻结包的照片深度明确提示不可用，不会启动下载。
- 同列坐标/宽度与 1/2/3 列布局检查通过，键盘选择通过；200% DPI 的 1024×720、1280×860、1600×900 请求尺寸下，三属性页关键按钮的完整矩形可达。后两实际尺寸受屏幕限制为 1280×785、1282×785，不混淆请求值和实际值。
- 完整/无切片器验收均正常退出，父进程子进程查询为空。

证据为 baseline_33_tests.log、gallery_layout.json、ui_200.log、isolated_launch.json、packaged_*/acceptance.json、geometry_source_verification.json 及实际窗口截图。截图通过 Qt 窗口与同位置 VTK framebuffer 组合，未修饰模型渲染。

未执行干净 OS、另一台机器、完整 DPT 源码推理、硬件打印和系统级安装器验收；不声称通过上述内容。P5 最后仅独立提交，不进入 P6、不合并 main、不推送 GitHub、不创建正式 Release。
