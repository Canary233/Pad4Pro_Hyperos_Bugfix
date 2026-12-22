# OPPO Pad4 Pro · HyperOS 4 适配模块

适用于 OPPO Pad4 Pro（OPD2409）运行一加平板 2 Pro 的 **HyperOS 4.0.6.0 v5** 移植包。

**[下载 KernelSU 模块](https://github.com/Canary233/Pad4Pro_Hyperos_Bugfix/releases/latest)**

## 修复内容

| 功能 | 修复内容 |
| --- | --- |
| OPPO Pencil 2 | 适配触笔固件、手写笔设置、侧键与息屏速记。磁吸时读取笔端电量，显示小米原生充电提示。 |
| Wi-Fi | 修正旧配置导致的 MAC 取址错误，恢复本机出厂地址。 |
| 机型显示 | 「关于本机」显示 OPPO Pad4 Pro。 |
| 蓝牙音频 | 由独立的 LHDC v5 模块提供软件编码。 |
| 音频待机 | 灭屏持续空闲时，检测扬声器通道残留和音频 DSP 时钟占用，确认异常后重启音频服务。 |
| 跨设备通知 | 修复设备发现及接收通知的应用选择。 |
| 应用商店 | 缩短 Analytics 请求超时导致的下载等待。 |
| 待机 | 修复三个高通服务的 lseek 兼容问题，降低触笔后台轮询。Millet 沿用作者 v5。 |

## 安装与更新

1. 在 Releases 的 **Assets** 中下载 `Canary233-OPD2409-KSU-*.zip`，用支持 `initrc` 的 KernelSU 管理器从本地安装并重启平板。
2. 后续在 KernelSU 的「模块」页刷新，点击更新并确认安装，完成后重启。旧版若缺少在线更新入口，先按第一步覆盖安装一次。

LHDC v5 请单独安装 [Canary233-OPD2409-LHDC 模块](https://github.com/Canary233/Pad4Pro_Hyperos_Bugfix/releases/latest)。综合模块不再覆盖 Bluetooth JNI。
