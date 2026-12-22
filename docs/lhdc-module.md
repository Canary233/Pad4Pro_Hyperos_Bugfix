# 独立 LHDC v5 模块

模块 ID 为 canary233_opd2409_lhdc，作者为 Canary233，当前版本为 v1.0.0。适用于项目号 24924、HyperOS 4.0.6.0 v5/v5.1 移植包。

## 功能

模块只挂载软件版 Bluetooth JNI 到 /vendor/btfix/libbluetooth_jni.so。作者原包的 btfix.rc 会把该路径加载到 Bluetooth APEX。模块不包含触笔、Wi-Fi、机型、通知、音量或待机修复。

综合修复模块从 v1.0.10 起不再覆盖 Bluetooth JNI。两个模块可以同时安装，LHDC 模块负责蓝牙音频，综合模块负责其他适配。

## 构建

在仓库根目录运行 python3 -B src/build-lhdc-module.py。脚本会校验 JNI 资产并生成 Canary233-OPD2409-LHDC-v1.0.0.zip，同时更新 lhdc-update.json。

## 实机验证

安装后完整重启。KernelSU 动作页会检查 vendor 路径、Bluetooth APEX 路径和 Bluetooth 服务。实际耳机协商与播放应在目标设备上复测。
