# P5 软件打包与独立验收报告

## 候选包

PyInstaller 6.22.3 / onedir，目录 dist/LayerLab，入口 LayerLab.exe；嵌入 CPython 3.14.7 x64。当前目录约 564.7 MiB。不是 onefile，不依赖开发虚拟环境激活。

packaging/LayerLab.spec 明确列出 Python 运行源码、QSS、SVG/图标、六套样例、真实缩略图和十份课程素材。Qt/VTK/NumPy/OpenCV 的 hooks 与隐藏导入负责插件及 DLL；核心源码以物理文件放入 _internal/app，保持历史相对加载关系。此做法避免动态导入被错误折叠到冻结包根目录。VCRUNTIME140 与 VCRUNTIME140_1 已随依赖收集。

requirements-build.txt + packaging/build.ps1 可重复执行；构建解释器必须为 CPython 3.14 x64。源码、工具版本和构建日志保留；没有承诺二进制按位可重复。

## 独立目录真实测试

最终 EXE 复制到项目外 D:/Temp 下的中文与空格目录；进程工作目录也不在项目内。清除 PYTHON、HF、LAYERLAB 与 Qt 插件开发环境变量，PATH 仅保留系统目录。EXE 自报 frozen=true，sys_path 全部位于复制目录，未引用开发工程或 .venv-build。

完整和无 Prusa 两种模式退出码均为 0；测试结束后通过进程退出状态及 Win32_Process 父进程查询检查，无残留子进程。独立运行位置、PID、耗时和进程检查在 isolated_launch.json；细节在 packaged_full/acceptance.json 与 packaged_no_prusa/acceptance.json。

## 验收覆盖

六模板打开且原件不变；模型变换与阵列；安装板布尔；中文/空格路径 STL 导入导出；工程另存回读；设置写入；10 张素材真实解码并从素材库选择 Face 深度图；灰度浮雕 159,996 面；Prusa 2.9.6 实际切片 27 层 / 6,325 段；第 13 层定位与播放暂停。未配置切片器时无任务、无假路径；照片深度在基础版明确不可用，普通模型和灰度功能继续工作。

图库在 480/820/1120 逻辑宽度下分别为 1/2/3 列，检查键盘右键选择；另验证同列横坐标、单元宽度一致，避免 Qt 原生图标布局出现错位。

## 环境限制与正式分发边界

本次是同一 Windows 11 主机上的隔离构建环境及项目外部署目录验证，**不是干净 Windows 虚拟机或第二台机器**。GPU 为 RTX 4070 Laptop，OpenGL 4.5；未验证所有驱动与 Windows 版本。EXE 未签名，未做实体打印。普通功能可独立运行的结论只限本机实测覆盖。

基础版不含完整照片 AI 推理环境；完整源码提供可选方案，不声称所有课程实验都打包成功。归档是本地候选验收包，不是正式 Release。第三方对应源码供给及部分素材再分发许可仍须在公开发布前落实，见 notices。
