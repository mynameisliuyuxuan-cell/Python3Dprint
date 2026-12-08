# P5 交付证据

P5_CHANGELOG.md、P5_PACKAGING_REPORT.md、P5_REGRESSION_REPORT.md、P5_DEPENDENCY_MANIFEST.md 为主要报告。P5_PRIVACY_REVIEW.md 与 privacy_audit.json 记录公开内容检查和用户素材授权的处理。

packaged_full 与 packaged_no_prusa 中的 acceptance.json 和截图来自真正冻结 EXE，isolated_launch.json 保存独立目录与退出检查；source_acceptance 是隔离 Python 环境的源码运行，不把它混作打包证据。初始缺依赖失败日志保留，最终 33 项见 baseline_33_tests.log。

packaging/build.ps1 构建，packaging/validate_candidate.py 独立目录验收；基础软件在 dist/LayerLab，归档在 release（均不进入 Git）。只做本地候选交付，尚无干净 Windows VM 验证、数字签名或正式 Release。
