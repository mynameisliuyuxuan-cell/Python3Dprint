# LayerLab V1.0-course：P1 基线报告

日期：2026-12-08（Asia/Shanghai）。本次仅执行 P1；提交后停止，等待验收，不自动执行 P2。

## 1. Git 基线与保护

- 检查时位于 main，工作区及暂存区均干净，没有需要暂存或覆盖的用户修改。
- 起点提交：`7ccc5c4a33387c6d6599ff3895ddcb5f431060a8`。
- 从上述提交新建并切换到 `release/v1.0-course`，没有合并到 main，也没有推送远程。
- 当前源码版本保持 `0.3.0-course`；`1.0-course` 是目标版本，本轮不改版本号。
- 产品顶层源码和样式测试前后 SHA-256 相同，清单见 `docs/release_v1/P1/source_sha256.json`。本次提交只增加报告、基线运行脚本、日志与截图。
- 学期历史、原始模型、已有六套实用模型全部保留。测试产生的 STL/切片临时文件使用现有临时目录流程。

## 2. 阅读范围及历史记录的解释

已读取根目录 `DESIGN.md`、`1208/README.md`，以及 `docs/final_ui/` 下全部 Markdown 验收/改造文档和 JSON 数据记录。

Markdown：AUDIT.md、CHANGELOG_UI.md、FINAL_ACCEPTANCE.md、PRODUCT_STAGE3.md、REFERENCE_LAYOUT.md、REGRESSION.md。JSON：depth_verification.json、final_acceptance_results.json，以及 before/、after/、product_after/、reference_after/ 的 metrics.json。

DESIGN.md 部分措辞停留在旧版布局和旧名称，CHANGELOG_UI.md 的左侧对象栏已被后来的单侧布局替代；REFERENCE_LAYOUT.md 的 DPT 权重待决项已在 FINAL_ACCEPTANCE.md 中解决。P2 应更新当前规范与实际界面的对应关系，但保留这些历史记录，不直接把历史缺陷当作当前缺陷。

## 3. 实际架构

| 部分 | 当前实现 |
|---|---|
| 入口 | `1208/model_editor_1208.py` → `workbench_1208.py` |
| GUI / 渲染 | PyQt6 / VTK |
| 加工 | trimesh + Manifold，`mesh_tools_1208.py` |
| 展示叠加 | final_ui_1208.py → product_ui_1208.py → compact_ui_1208.py |
| 继承关系 | workbench → editor_base_1208 → 1117 图片浮雕查看器 → 1110 模型查看器 |
| 浮雕 | OpenCV 图片读取/预处理；灰度高度或本地 Intel/dpt-large 相对深度；VTK 网格 |
| 切片 | 1027/prusa_support_bridge.py → 本机 PrusaSlicer |
| 工程 | .meshwork 保存原网格、参数和结果；STL 保存几何 |

实际基线环境为 Windows / 系统 Python 3.14，依赖延用已安装环境；这不是干净环境或打包成功证明。

## 4. 本轮重新运行结果

| 检查 | 结果 | 原始证据 |
|---|---|---|
| 9 项几何检查 | 全部通过，退出码 0 | docs/release_v1/P1/test_mesh_1208.py.log |
| 8 项交互/工作流检查 | 全部通过，退出码 0 | docs/release_v1/P1/test_practical_1208.py.log |
| 七个主要工作区 | 当前版本实际运行并保存 | docs/release_v1/P1/before/*.png |
| 实际安装板切片 | 27 层、6,325 段挤出路径 | before/metrics.json、capture.log |
| 产品源码保持不变 | 前后哈希一致 | source_sha256.json、results.json |

几何测试覆盖三种布尔的已知体积、空结果/相离、空腔、接触、变换、矩形/环形阵列、非法输入、中文 STL 导出回读。交互覆盖固定单位及步进、比例/尺寸/撤销、工具显示、工程回读、过期预览保护、对齐/净空间距、多孔流程及送入切片。

七张截图：01_empty、02_transform、03_boolean、04_array、05_slice_settings、06_print_preview、07_image_relief。窗口 1440×900 逻辑像素，实际 DPR 1.5。打印截图使用实际切片的中间层，不是设计概念图。Qt grab 不包含原生 OpenGL 子窗口，因此按既有捕获方法补入同窗口的真实 VTK framebuffer。

图片浮雕页面本轮仅导入高度图并记录参数页；视窗可能保留此前安装板，不能将其当作新生成浮雕。本轮不重新执行照片估深度、摄像头验证、实物打印或打包；之前的通过记录只作为历史证据。P1 不等于 P5/P6 发布与课程验收。

## 5. Skill 实际状态、适配与许可

检查范围：本机 `.codex/skills`、`.agents/skills` 和 `.codex/plugins/cache` 中 SKILL.md 路径；未找到不等于世界上没有该工具。

| Skill | 本机状态 | 核对的许可 | 对当前 Qt 项目的适用方式 |
|---|---|---|---|
| Unslop | 已安装，`.codex/skills/unslop/SKILL.md` | CC BY 4.0（本地头部声明） | 沿用视觉层级、间距、克制配色与逐项审查原则；保留作者归属。网页实现步骤不能原样套用 |
| Impeccable | 未在上述目录找到 | 官方仓库 Apache-2.0 | 可借鉴审查/精修方法；不把浏览器或 Web 实现视为 Qt 插件 |
| UI/UX Pro Max | 未在上述目录找到 | 官方仓库 MIT | 可参考设计与可访问性知识；没有证据证明可直接生成正确 PyQt/VTK 代码 |

本轮没有安装后两者，没有运行其工作流，也没有引入 React、Tailwind、浏览器运行时或收费服务。许可只按当前文件标识记录；正式分发若复制资源/代码，应在 P5 核对实际内容及相应通知。

官方来源（2026-12-08 核对）：

- Impeccable：https://github.com/pbakaus/impeccable；许可 https://raw.githubusercontent.com/pbakaus/impeccable/main/LICENSE
- UI/UX Pro Max：https://github.com/nextlevelbuilder/ui-ux-pro-max-skill；许可 https://raw.githubusercontent.com/nextlevelbuilder/ui-ux-pro-max-skill/main/LICENSE
- Unslop：https://github.com/heydamir/unslop；本地作者 Damir Sokolovsky、CC BY 4.0 声明已存在于项目设计记录。

## 6. 当前风险与后续边界

1. 三个展示模块顺序叠加，存在前一层配置被后层覆盖、隐藏控件仍参与状态同步的风险；P2 先画职责表并补行为检查，再决定是否小步整合。
2. 右侧仍同时承载对象、任务属性及固定结果动作，长名称、窄窗与多 DPI 可达性需逐页审查。
3. 当前相机导航是 VTK CameraOrientationWidget，不是完整 CAD 六面 ViewCube；不可在介绍里夸大。
4. 模型配色和视角入口曾从工具栏迁移；后续调整要确认入口可达、信号未断连。
5. 编辑源模型、计算预览和切片快照必须继续区分，不能让 UI 状态误示为同一份几何。
6. 现有入口/跨日期导入和本机绝对路径、DPT 缓存与 Prusa 可执行程序依赖，需在 P5 专门处理；P1 不改动这些架构。
7. 只运行当前本机环境，不能宣告独立安装、PyInstaller 打包或公开分发已完成。

## 7. 待验收后的 P2 实施清单（本轮未执行）

- [ ] 以本轮七张截图为唯一新基线，更新 DESIGN.md 当前名称、布局与组件规范，保留旧阶段文档。
- [ ] 梳理 final_ui、product_ui、compact_ui 的样式/控件迁移/信号/定时器职责与覆盖关系。
- [ ] 逐页检查任务导航、对象关系、固定单位、步进、禁用态及长文本；先修可达性再修装饰。
- [ ] 统一图标、字体、间距、按钮、下拉、滚动条和成功/失败/空/忙状态。
- [ ] 调整浮雕、切片及预览页时保留全部原操作与输入语义。
- [ ] 每一小步复跑受影响交互及几何测试；UI 整合必须先有回归证据，不做高风险“清理”。
- [ ] 相同样例和画布条件保存前后图，记录实际 DPI、尺寸及未测项。
- [ ] P2 独立提交、交付报告并等待验收；不自动进行 P3。

## 8. P1 交付与停止条件

本报告、docs/release_v1/P1/ 中日志/截图/哈希/可复跑捕获脚本为 P1 交付。P1 提交父节点为 7ccc5c4；main 保持原提交。未更改产品版本、未合并 main、未上传远程、未开始 P2。
