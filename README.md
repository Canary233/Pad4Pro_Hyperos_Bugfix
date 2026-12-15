# OPPO Pad4 Pro · HyperOS 4 适配模块

**Canary233 · v1.0.5**　适用于 OPPO Pad4 Pro（OPD2409，项目号 `24924`）运行一加平板 2 Pro 的 HyperOS 4.0.6.0 **v4（12.14）** 移植包。

**[下载 KernelSU 模块 v1.0.5](https://github.com/Canary233/Pad4Pro_Hyperos_Bugfix/raw/refs/heads/main/downloads/Canary233-OPD2409-KSU-v1.0.5.zip)** · [实机测试](docs/verification.md) · [构建方法](docs/build.md)

## 安装

1. 确认平板已能正常启动 v4，系统版本为 `OS4.0.6.0.XPYCNXM`。KernelSU 需要支持早期加载和 `initrc`，实测版本为 ksud 3.3.1。
2. 打开 KernelSU 管理器，进入「模块 → 从本地安装」，选择 `Canary233-OPD2409-KSU-v1.0.5.zip`。下载入口也在 [downloads](downloads/) 目录中。GitHub 的「Download ZIP」是源码压缩包。
3. 完整重启平板，点击模块的「动作」。应看到 `v4 模块挂载完成` 和「触笔与 WLAN 服务运行中」。打开系统设置里的「手写笔与键盘」后再执行一次，可检查对应进程加载的文件。

模块通过挂载和启动脚本生效，安装无需刷写分区或清除数据。需要回退时，在 KernelSU 停用或卸载模块后重启即可。切换 ROM 版本前请先停用模块，版本号相同的移植包也可能存在文件差异。

## 适配范围

| 功能 | 处理方式 |
| --- | --- |
| OPPO Pencil 2 | 提供项目号 24924 的固件、手写笔设置、侧键和息屏速记支持。磁吸时读取笔端电量，调用小米原生充电提示。 |
| Wi-Fi 与机型 | 使用本机信息读取出厂 MAC，识别会导致取址错误的旧配置。「关于本机」显示 OPPO Pad4 Pro。 |
| 蓝牙与音量 | LHDC v5 软件编码，150 档媒体音量，单独调整外放低音量曲线。 |
| 跨设备通知 | 适配 MiLink 设备发现和接收通知的应用选择。 |
| 应用商店 | 处理 Analytics 请求超时导致的下载等待。 |
| 待机 | 处理高通服务崩溃、Millet 和 iorapd 重试，减少温控与触笔轮询开销，按屏幕状态调整 WLAN 空闲延迟。 |

无线副屏沿用 v4 的设备名回退逻辑。查找设备和 WPS PC 沿用原包实现。键盘配对工具在电脑端单独使用。模块 ID 为 `canary233_opd2409`，作者为 **Canary233**。
