# P3 渲染性能报告

环境：VTK 9.7.1，NVIDIA GeForce RTX 4070 Laptop GPU；OpenGL 4.5 NVIDIA 566.24。完整能力列表见 after/hardware.txt。未更新驱动或增加渲染依赖。

## 测量方法与边界

六个模型同一窗口、正交相机和对象显示状态；before 原图在 P3 接入前采集。每种 AA 模式预热 3 帧，8 次 Render() 墙钟时间，记录中位数与 P95。这是提交帧耗时，并非 GPU 独立耗时或持续交互 FPS。原始数据在各模型 JSON 和 capture_after.log。采样规模小，不能据此宣称性能加速。

| 模型 | 改造前 无AA中位数 ms | 改造后 FXAA中位数 ms | 改造后 FXAA P95 ms |
|---|---:|---:|---:|
| 安装板打孔 | 3.39 | 2.66 | 2.94 |
| L 形安装支架 | 2.94 | 2.62 | 2.97 |
| 六孔法兰盘 | 3.06 | 2.84 | 3.11 |
| 电子盒外壳 | 2.76 | 2.87 | 3.39 |
| 图片浮雕 / STL | 2.86 | 2.86 | 3.15 |
| 高面数 STL · 327,680 面 | 3.25 | 2.79 | 3.14 |


安装板额外执行固定 2° 步长相机旋转，预热 5 帧后测量 40 帧；Render()+WaitForCompletion() 等待 GPU 完成。改造前中位数 4.71 ms / P95 5.79 ms；改造后 5.01 / 5.86 ms。全部逐帧值见 interaction.json；本机测试未发现明显交互性能退化。不等同于低配显卡或长时间压力测试。

## 抗锯齿决策

分别请求关闭、FXAA、4x MSAA；after/aa_none.png、aa_FXAA.png、aa_MSAA4.png 为同一安装板实际帧。MSAA4 记录的是请求采样数，Qt 已创建的 OpenGL 上下文不能据此保证实际拥有 4x 采样；不将该值标为硬件实测采样数。最终采用 FXAA、MSAA=0，保留既有深度剥离参数和线框防共面方案。没有引入 SSAO、HDR 或透明实体叠加，避免答辩环境风险。

## 显存

nvidia-smi 可读整机显存，改造前该次快照 NVIDIA GeForce RTX 4070 Laptop GPU, 2302 MiB, 8188 MiB，改造后 NVIDIA GeForce RTX 4070 Laptop GPU, 2308 MiB, 8188 MiB。后台程序会变化，这些数值不能相减推算本程序显存。Windows 驱动返回各进程 used_gpu_memory=[N/A]，单进程显存对比未能完成。原始返回保存在 interaction.json；未以 CPU 网格大小替代显存。
