# P3 交付证据索引

- comparison/P3_OVERVIEW.png：七类真实 framebuffer 前后总览。
- before、after：六类模型原始帧、实际路径、四视角、八个软件工作区状态；各 JSON 保存原始数据。
- comparison：同条件并排；左为改造前，右为改造后。
- P3_RENDERING_CHANGELOG.md：真实实现和边界。
- P3_PERFORMANCE_REPORT.md：AA、静态提交耗时、等待 GPU 的交互耗时和不可测显存说明。
- P3_REGRESSION_REPORT.md、geometry_consistency.json：功能和几何证据。
- baseline_tests.log、capture_after.log、interaction_before/after.log、ui_pipeline_*.log：实际测试输出。

原始六模型 before 帧在 P3 安装前保存。追加的完整 UI / 交互 before 通过跳过 P3 唯一安装入口重现 P2 展示，新增 visibility 守卫在未安装模式不执行；没有修改主分支或切换业务算法。p3_capture.py / p3_interaction.py 接受 before 或 after，必须先有对应 before 相机元数据再拍 after。重新采集会覆盖本目录同名证据，建议先复制目录再运行。

p3_finalize.py 校验前后几何、原始 STL 哈希、相机、保护文件哈希，并重建图像对比和报告；它只进行证据处理。运行需使用项目已安装 PyQt6/VTK/trimesh 的 Python，实际切片依赖本机 PrusaSlicer。数据中的个人电脑路径是实测环境，发布可移植性将在 P5 审查。

阶段停在 P3 独立提交；未进入 P4，未合并 main，未推送 GitHub。
