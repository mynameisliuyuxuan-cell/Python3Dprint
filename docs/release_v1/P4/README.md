# P4 交付索引

- P4_CHANGELOG.md：实现、入口与边界。
- P4_REGRESSION_REPORT.md：33 项测试、实际打印预览和 DPI 验证。
- comparison/P4_RENDER_OVERVIEW.png：P3 / P4 同条件光照对照。
- after/ui_library.png：真实示例库；其缩略图资源位于 1208/assets/examples。
- after/ui_stale_slice.png：旧源已失效、路径清空与重新转交入口。
- after/ui_01_empty.png 至 ui_08_relief_generated.png：真实工作区截图。
- geometry_verification.json：几何、导出文件与示例保护证明。
- actual_run.json、all_tests.log、actual_run.log、ui_pipeline_*.log：真实测试数据。

重新运行 1208/test_experience_1208.py 使用临时 INI，不写生产 QSettings。运行全部测试可使用 unittest discover -s 1208 -p "test*1208.py"；建议设置 LAYERLAB_SETTINGS_FILE 指向测试 INI，避免原有界面测试读写生产偏好。生产偏好使用 Qt 的 LayerLab / Course 命名空间，不存网格。p4_capture.py 是本机验收脚本，依赖现有 Prusa 安装；重跑会覆盖同名截图与证据工程，需先备份。

工作分支 release/v1.0-course，基线 64a84d3；完成 P4 独立提交后停止，不自动进入 P5、不合并 main、不推送远端。
