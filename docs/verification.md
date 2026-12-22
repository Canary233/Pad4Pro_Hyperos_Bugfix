# v1.0.11 启动脚本回归修复

首次 v1.0.10 重启验证发现，移除媒体音量 XML 后启动脚本仍遍历旧 XML 通配符，导致后续挂载提前退出。已移除该通配符并保留 seccomp 策略遍历，重新构建 v1.0.11。

# v1.0.10 移除已由 v5 原包提供的修复

禁用 v1.0.9 及独立验证模块后，在作者 v5.1 原包上通过 USB ADB 完整重启。ro.config.media_vol_steps 为 150，dumpsys audio 的 STREAM_MUSIC 最大档数为 150，确认媒体音量无需模块覆盖。

原包的 millet_monitor 启动后保持同一 PID 4359，约 57 秒观察期间状态为 running，没有出现 MILLET_EPOLL、failed to create socket 或 netlink 31 错误。确认 v5 原包已经处理 Millet，模块移除了 init.milletmonitor.rc 的 oneshot 修改和 stop millet_monitor initrc 规则。

模块仍保留三个高通服务的 lseek seccomp 兼容修复。

# OPPO Pad4 Pro 实机测试## v1.0.11 拆分独立 LHDC 模块

综合模块不再挂载 Bluetooth JNI。独立模块 `canary233_opd2409_lhdc` 负责 LHDC v5 软件编码，构建脚本生成 `Canary233-OPD2409-LHDC-v1.0.0.zip`。安装与耳机协商复测待完成。


## v1.0.9 移除弃用的温控适配

模块构建配置已移除温控脚本、对应 SELinux 放宽和数据库重标签逻辑，同时取消依赖该脚本的 WLAN 空闲延时调节。ZIP 静态检查确认不含相关脚本、策略或 iorap 覆盖。2026-12-18 通过 USB ADB 安装 v1.0.9 并重启，A 槽启动完成，SELinux 为 Enforcing，KernelSU 显示 v1.0.9 已启用。启动日志没有温控脚本或相关策略记录。解锁后 PowerKeeper 进程运行。通过 USB ADB 拉取数据库副本后执行只读 SQLite `quick_check`，结果为 `ok`。未观察到 `SQLITE_CANTOPEN` 或相关 AVC 拒绝。数据库当前 SELinux 标签为 `mi_perfmode_db`，日志显示 PowerKeeper 已正常绑定性能服务。

v5 作者包与 v4 的 ODM 中 30 个名称涉及 Wi-Fi、MAC 或 NVRAM 的文件逐项比较，未发现哈希差异。NVRAM 服务、Wi-Fi 初始化脚本、配置文件及版本标记均相同。模块仅在检测到旧 persist 配置精确包含已知过时选项时才挂载原厂配置，串号属性也仅在系统属性为空时补入，因此 v5 新的 Wi-Fi 取址流程不会被无条件覆盖。模块升级后的 Android 实测中，`wifi_sta_factory_mac_address`、`wlan0` 与 `WifiInfo` 地址均为 `50:05:6e:4a:35:bd`，`addr_assign_type=0`，已连接网络使用设备 MAC（`useRandomizedMac=false`），DHCP 和网络连接正常。升级前快照曾读到另一地址 `2c:0d:cf:fe:30:01`，本次确认升级后的地址在当前启动中与工厂地址一致；尚未进行第二次重启以验证跨启动稳定性。

## v1.0.8 媒体外放低档

2026-12-16，OPD2409、一加 v4。KernelSU 安装成功，音频空闲时挂载候选模块中的 audio_policy_volumes.xml，重启 audioserver 后核对运行曲线。完整重启后的加载待复测。

- 读取外放、A2DP、有线耳机的 0 至 150 档，共 453 个 AudioSystem 返回值。各路增益单调不降，仅外放第 1 至 29 档降低。第 1、2 档为 −54 dB，第 6 档为 −46.8 dB，第 9 档为 −42 dB，第 30 档为 −30 dB。
- AudioFlinger 实测外放零档为静音，第 1 档为 −54 dB 且未静音。两次测试音各写入 96000 帧，各记录一次缓冲欠载。随后媒体应用正常播放。
- 安装包与 v1.0.7 相比仅 module.prop 和媒体外放策略 XML 内容变化。构建器已测试原始策略、旧版独立曲线、新版曲线和未知输入。

## v1.0.7 音频 DSP 待机恢复

2026-12-16，OPD2409、一加 v4。六条输出待机时，音频 HAL 仍持有扬声器与反馈 PCM 通道，ADSP 报告两路时钟请求和 AUD_20001000 延迟限制。确认空闲后手动重启音频 HAL，通道关闭，ADSP、vlow、vmin 休眠计时恢复增长。触发通道残留的上层操作仍待复现。

- 外放测试写入 96000 帧。播放时检测到两条通道，活动音轨检查阻止恢复。正常结束以及两路并发中断开一路后，通道均自动释放。
- 在平板上回放之前的故障时钟记录，模拟文件描述符并拦截重启请求。两次确认、亮屏取消、触发一次及冷却测试通过。自然复发时的自动重启尚待观察。
- 安装包共 23 项，与 v1.0.6 相比仅版本信息和合成后的服务脚本发生变化。KernelSU 已完成安装，当前开机周期已加载新版脚本。完整重启后的复测待完成。

## v1.0.6 在线更新

2026-12-15，HyperOS 4.0.6.0 v4，KernelSU 管理器和 ksud 均为 3.3.1。

1. 在测试机已安装的 v1.0.5 上补入更新清单地址，版本码仍为 10005。原版 v1.0.5 用户需要先手动安装支持在线更新的版本。
2. 打开 KernelSU「模块」页，模块显示「更新」。点击后管理器加载了 v1.0.6 中文更新说明。确认更新后，管理器从 [GitHub Releases](https://github.com/Canary233/Pad4Pro_Hyperos_Bugfix/releases/tag/v1.0.6) 下载附件并完成安装。
3. 重启后，管理器显示 v1.0.6，模块已启用，同版本的更新提示消失。平板下载包、21 个安装文件和 12 个挂载目标全部核对通过。
4. Wi-Fi 出厂地址、DMS 和当前联网地址一致。打开「手写笔与键盘」后，蓝牙、Analytics、MiLink 和 SecurityCoreAdd 均已映射修补文件。

## v1.0.5 安装验证

2026-12-15，在 OPPO Pad4 Pro（OPD2409，项目号 24924）上安装 v1.0.5，完整重启。系统为一加平板 2 Pro 移植的 HyperOS 4.0.6.0 v4，KernelSU 用户空间版本为 3.3.1。此次为同版本覆盖安装，验证了最终文案和实际加载情况。

| 测试项 | 观察结果 |
| --- | --- |
| 安装与启动 | A 槽启动完成，SELinux 为 Enforcing。模块版本 v1.0.5，描述为「OPPO Pad4Pro适配，当前适配版本v4」。 |
| 文件 | ZIP 共 23 项。主脚本记录 11 项挂载。电脑独立比对了 12 个目标文件、21 个安装文件和 1 份平板下载目录中的 ZIP，34 项全部一致。 |
| 进程 | 打开「手写笔与键盘」后，蓝牙、Analytics、MiLink 和 SecurityCoreAdd 四个进程都已映射修补文件。 |
| Wi-Fi | 驱动采用默认 MAC。当前网络使用设备 MAC，DMS、Android 出厂地址和 wlan0 一致，默认路由已建立。开启随机地址的网络可使用不同的 wlan0 地址。 |
| 触笔 | 笔处于分离状态，息屏速记已开启。息屏时手势值为 `40001`，亮屏后恢复为 `1`，手写笔设置冷启动成功。 |
| 电源管理 | WLAN 空闲延迟息屏 200 ms、亮屏 500 ms。三个高通服务和温控服务均为 running，Millet 与 iorapd 为 stopped。 |
| 机型与音量 | 系统机型属性为 `OPPO Pad4 Pro`，媒体音量为 150 档。 |
| 构建复查 | 在 Arch Linux WSL 中使用仓库脚本、预编译组件和 v4 原包重建，输出 ZIP 与平板实测包逐字节一致。 |

## 验证边界

本次使用 USB 供电，整夜放电率需要拔线测量。非满电磁吸、落笔与侧键、耳机 LHDC v5 协商和播放、跨设备消息送达、商店实际下载仍需在对应场景复测。

## 如何复查

重启后在 KernelSU 点击模块的「动作」，可查看挂载、进程映射、Wi-Fi 地址一致性与服务状态。若显示「暂未检测到文件映射」，先打开对应功能，再执行一次。故障排查可查看模块目录中的 `boot.log`。
