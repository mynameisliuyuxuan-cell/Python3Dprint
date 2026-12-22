# LayerLab · 统一工作区（源码候选，非 Windows 安装包）

## 从这里验证
1. 在已有工作环境启动根目录 `python main.py`。点击“模型与切片”，打开六套示例之一，或把自己的封闭 STL 载入主体 A。
2. 点顶部“周期多孔”或“梯度多孔”页签。选“主体 A → 读取外形”。几何按工作台的毫米坐标以独立的内存快照传入，不再绕经临时 STL。
3. 待有效封闭实体生成后，将目标设为“工具 B”并送回。现在同一窗口内可以对照原来 A 与生成后的 B；要查看切片设置，可将送回目标设为“切片设置”。
4. 再切回刚才的多孔页，参数与预览保留。回模型页修改来源几何后，旧的快照禁止传回：必须重新读取并生成。新建或成功切换工程时清理旧页；计算期间先完成/取消计算，再关闭。

## 架构边界
同一主窗口有三个惰性创建的功能页，原两套求解器及各自视口复用，不是另一个启动器。可继续单独启动原先的两个课堂模块。工作台仍须用户明确选定来源 A/B/加工结果，以及送回 A/B/切片，绝不会默默覆盖原件。多孔页参数只在本次会话中保留，旧 `.meshwork` 序列化格式没有改；不宣称可跨重启恢复多孔参数。没有修改算法、切片参数和实验结果。云端源码测试不代替真实 Windows 显卡、EXE 或实体试打印；实际 G-code 仍依赖用户本机配置的 PrusaSlicer。

## 源码与回滚
- 稳定基线：`release/v1.0-course` 提交 `fd24c1bb4c8364656b190e0c9125aa3cd048d29d`。保留它及原打包目录，不要用本次源码替换原 EXE 的内部文件。
- 候选分支：`feature/unified-workspace`；云端本地标签 `baseline/unified-workspace-fd24c1b` 指向同一稳定提交。没有推送任何分支、标签或 Release。
- 推荐用独立仓库应用交付包中的增量 bundle：先克隆原远端仓库，进入新目录，执行以下命令（调整 bundle 路径）：

```powershell
git bundle verify "../git/feature-unified-workspace.bundle"
git fetch "../git/feature-unified-workspace.bundle" refs/heads/feature/unified-workspace:refs/heads/feature/unified-workspace
git switch feature/unified-workspace
```

- 需回到基线时，保留已修改的工作文件再切换到稳定分支，或直接使用原来没有动过的安装目录。`git/changes.patch` 为同一改动的 git format-patch，不要和 bundle 重复应用。
- 测试入口：`python -m unittest discover -s 1208 -p test_unified_workspace_1208.py -v`，图形入口自检 `python main.py --acceptance-dir ./acceptance --no-prusa`。本机已配置正确切片器时可去掉 `--no-prusa`。输出目录请选择新的空目录。

### 无显示器的云端
可用 `QT_QPA_PLATFORM=offscreen EGL_PLATFORM=surfaceless python packaging/cloud_gui_check.py main.py --acceptance-dir ./acceptance --no-prusa`。这个测试适配器只避免将 Qt 的虚拟 winId 当作真实窗口传入 Mesa EGL；使用实际软件 OpenGL 渲染器，不替代模型、切片或断言。Windows 正常启动不使用适配器。
