#!/system/bin/sh
[ "$KSU" = true ] || abort '请从 KernelSU 管理器安装'
/data/adb/ksud initrc --help >/dev/null 2>&1 || abort '需要支持 initrc 的 KernelSU，实测版本 3.3.1'
ui_print '- Canary233 · 安装独立 LHDC v5 模块'
for file in early.sh post-fs-data.sh action.sh payload/vendor/btfix/libbluetooth_jni.so; do
    [ -s "$MODPATH/$file" ] || abort "模块缺少 $file"
done
/system/bin/sh "$MODPATH/early.sh" check || abort '只支持 OPPO Pad4 Pro 项目号 24924 的 HyperOS 4.0.6.0'
set_perm_recursive "$MODPATH/payload" 0 0 0755 0644
set_perm "$MODPATH/early.sh" 0 0 0755
set_perm "$MODPATH/post-fs-data.sh" 0 0 0755
set_perm "$MODPATH/action.sh" 0 0 0755
ui_print '- 安装完成，请完整重启平板'
