# 在 WSL 构建综合模块

使用 Linux 或 WSL，实测发行版为 Arch Linux。需要 Python 3.9 或更高版本、`curl`、`lpdump`、`dump.erofs` 以及支持 `--tar=f` 的 `mkfs.erofs`。用原包 ZIP 构建时，工作目录建议预留 15 GiB 空间。

准备一加平板 2 Pro 的 HyperOS 4.0.6.0 v5 原包，输入为含 `images/super.img` 的 ZIP 或解压目录。在仓库根目录执行以下命令，把最后一行的路径替换成实际原包路径。

```sh
mkdir -p .tmp
export TMPDIR="$PWD/.tmp"
python3 -B src/prepare-assets.py
python3 -B src/build-module.py '/path/to/v5.zip'
```

[素材准备脚本](../src/prepare-assets.py) 根据 [update.json](../update.json) 从 GitHub Releases 下载模块，提取并核对三个预编译 APK 和蓝牙 JNI 库。已有下载包时可执行 `python3 -B src/prepare-assets.py '/path/to/module.zip'`。触笔固件、JAR、脚本和策略片段在 [补丁素材](../src/补丁素材/) 中。

[构建脚本](../src/build-module.py) 调用 `patch-rom.py` 的分区读取与补丁规划逻辑，生成模块内的只读 `apps.erofs` 并逐项回读。构建成功后在仓库根目录输出模块 ZIP 和 `update.json`。安装包只作为 GitHub Release 附件发布。

KernelSU 模块不安装已弃用的温控脚本，不修改 PowerKeeper 数据库标签，也不调整 WLAN PCIe 空闲延时。

## 发布在线更新

1. 先从当前发布包准备素材。修改 [module.prop](../src/KernelSU模块/module.prop) 中的 `version` 并增加整数 `versionCode`，更新 [changelog.md](../changelog.md) 后重新构建。管理器依据 `versionCode` 判断是否有新版。
2. 核对 ZIP 内的版本和 `update.json` 一致，将源码、清单和说明提交到同一个提交。创建与 `version` 完全相同的 Git 标签，先推送该标签。
3. 在对应标签下创建 GitHub Release，上传生成的模块 ZIP。发布后检查清单中的 `zipUrl` 和 `changelog` 均可下载，并核对下载包。
4. 最后推送 `main`，使管理器读到新的 [更新清单](https://raw.githubusercontent.com/Canary233/Pad4Pro_Hyperos_Bugfix/main/update.json)。保留已发布的标签和附件，保证缓存的清单仍能访问对应版本。
