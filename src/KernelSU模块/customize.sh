#!/system/bin/sh
[ "$KSU" = true ] || abort '请从 KernelSU 管理器安装'
/data/adb/ksud initrc --help >/dev/null 2>&1 || abort '需要支持 initrc 的 KernelSU，实测版本 3.3.1'
[ -x /data/adb/ksu/bin/resetprop ] || abort '未找到 KernelSU resetprop'
ui_print '- Canary233 · 核对模块文件与 OPD2409 系统版本'
for file in apps.erofs start.sh action.sh post-fs-data.sh boot-completed.sh initrc/opd2409.rc pen/service.sh; do
    [ -s "$MODPATH/$file" ] || abort "模块缺少 $file"
done
/system/bin/sh "$MODPATH/early.sh" check || abort '只支持一加 v4 原包或已内置修复的 v24，请检查其他覆盖模块'
set_perm_recursive "$MODPATH/payload" 0 0 0755 0644
for script in post-fs-data.sh boot-completed.sh action.sh; do
    set_perm "$MODPATH/$script" 0 0 0755
done
ui_print '- 安装完成，请完整重启平板。动作按钮可查看运行状态。'
