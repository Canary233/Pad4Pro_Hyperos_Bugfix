# 在 WSL 构建综合模块

使用 Linux 或 WSL，实测发行版为 Arch Linux。需要 Python 3.9 或更高版本、`lpdump`、`dump.erofs` 以及支持 `--tar=f` 的 `mkfs.erofs`。用原包 ZIP 构建时，工作目录建议预留 15 GiB 空间。

准备一加平板 2 Pro 的 HyperOS 4.0.6.0 v4 原包，输入为含 `images/super.img` 的 ZIP 或解压目录。在仓库根目录执行以下命令，把最后一行的路径替换成实际原包路径。

```sh
mkdir -p .tmp
export TMPDIR="$PWD/.tmp"
python3 -B src/prepare-assets.py
python3 -B src/build-module.py '/path/to/v4.zip'
```

`prepare-assets.py` 从仓库 `downloads/` 下已发布的模块中提取三个预编译 APK 和蓝牙 JNI 库，按构建脚本中的指纹逐个核对。这四个组件以二进制形式提供。其他输入包括 `src/补丁素材/` 下的脚本、触笔固件、JAR 和策略片段。

`build-module.py` 调用 `patch-rom.py` 的分区读取与补丁规划逻辑，读取原包、生成模块内的只读 `apps.erofs` 并逐项回读。产物写入仓库根目录的 `Canary233-OPD2409-KSU-v1.0.5.zip`。可用以下命令与实测版本比较。

```sh
cmp Canary233-OPD2409-KSU-v1.0.5.zip downloads/Canary233-OPD2409-KSU-v1.0.5.zip
```

## 目录

- [KernelSU 启动和安装脚本](../src/KernelSU模块/) 负责版本判断、挂载、启动和动作检查。
- [补丁素材](../src/补丁素材/) 包含触笔、温控和 WLAN 逻辑。
- [构建入口](../src/build-module.py) 生成可安装模块。构建时的校验在电脑端执行，安装包内省去了校验清单和电脑端键盘工具。
