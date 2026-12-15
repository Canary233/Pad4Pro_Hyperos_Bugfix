#!/system/bin/sh
# Android mksh. Avoid blocking property service calls in post-fs-data.
set -eu
cd "${0%/*}"
BB=/data/adb/ksu/bin/busybox
RESET=/data/adb/ksu/bin/resetprop
fw=/odm/firmware/wireless_pen
mounted=
loop=
apps="$PWD/apps"

fail() {
    echo "停止加载 $*" >&2
    exit 1
}

check_rom() {
    [ "$(getprop ro.boot.prjname)" = 24924 ] || fail '项目号不符'
    [ "$(getprop ro.build.version.incremental)" = OS4.0.6.0.XPYCNXM ] || fail '系统版本不符'
    if [ "$1" = check ] && [ "$(getprop sys.opd2409.module)" = 1 ]; then
        variant=active
    elif [ -e /system_ext/etc/init/oppo-pencil.rc ]; then
        variant=v24
    else
        variant=v4
        [ ! -e /dev/iorap_dev ] || fail '内核已有 iorap 支持'
        [ "$(ls -A "$fw")" = 24926 ] || fail '笔固件目录已变化'
        [ "$(ls -A "$fw/24926")" = cps8601_firmware.bin ] || fail '笔固件内容已变化'
        for app in AnalyticsCore MiLinkOS4Cn SecurityCoreAdd; do
            for entry in /product/app/"$app"/*; do
                case "${entry##*/}" in "$app.apk"|oat) ;; *) fail "$entry" ;; esac
            done
        done
    fi
    echo "系统校验通过 $variant"
}

rollback() {
    for target in $mounted; do
        "$BB" umount "$target" || echo "回退挂载失败 $target"
    done
    if [ -n "$loop" ]; then
        "$BB" umount "$apps" 2>/dev/null || :
        losetup -d "$loop" || :
    fi
}

bind_readonly() {
    local target=$1 context=$2 source="$PWD/payload$1"
    if [ "$context" = erofs ]; then
        source="$apps$target"
    else
        chcon -R "u:object_r:$context:s0" "$source"
    fi
    "$BB" mount --bind "$source" "$target"
    mounted="$target $mounted"
    "$BB" mount -o remount,bind,ro "$source" "$target"
    [ "$source" -ef "$target" ] || fail "挂载回读异常 $target"
    echo "已挂载 $target"
}

apply_files() {
    trap rollback EXIT
    bind_readonly "$fw" vendor_file
    mkdir -p "$apps"
    loop=$(losetup -r -s -f "$PWD/apps.erofs")
    [ -b "$loop" ] || fail '无法分配只读循环设备'
    "$BB" mount -t erofs -o ro,nodev,nosuid "$loop" "$apps"
    bind_readonly /vendor/btfix/libbluetooth_jni.so erofs
    for file in payload/vendor/etc/seccomp_policy/*.policy payload/vendor/etc/*.xml; do
        bind_readonly "${file#payload}" vendor_configs_file
    done
    # The port's thermal_guard_exec lacks the file_type attribute for /data.
    /data/adb/ksud sepolicy patch 'allow thermal_guard_exec labeledfs filesystem associate'
    chmod 0755 payload/vendor/bin/thermal_guard.sh
    bind_readonly /vendor/bin/thermal_guard.sh thermal_guard_exec
    for app in AnalyticsCore MiLinkOS4Cn SecurityCoreAdd; do
        bind_readonly "/product/app/$app" erofs
    done
    "$BB" umount "$apps"
    losetup -d "$loop"
    loop=
}

wifi_config() {
    # An earlier diagnostic added a single override to the factory configuration.
    # Only accept the original v4 config plus this one line immediately before END.
    local cfg=/mnt/vendor/persist/wlan/WCNSS_qcom_cfg.ini
    local stock=/odm/vendor/etc/wifi/WCNSS_qcom_cfg.ini
    [ -f "$cfg" ] && [ ! -L "$cfg" ] && [ -f "$stock" ] || return 0
    "$BB" grep -qx '#OplusVersion=2025081410' "$stock" || return 0
    [ "$("$BB" grep -c '^read_mac_addr_from_mac_file=1$' "$cfg")" = 1 ] || return 0
    "$BB" sed '/^END$/i read_mac_addr_from_mac_file=1' "$stock" | "$BB" cmp -s - "$cfg" || return 0
    if "$BB" mount --bind "$stock" "$cfg"; then
        mounted="$cfg $mounted"
        echo 'Wi-Fi 已挂载原厂配置，跳过旧 MAC 文件优先选项'
    else
        echo 'Wi-Fi 原厂配置挂载失败'
    fi
}

set_default() {
    if [ -z "$(getprop "$1")" ] && [ -n "$2" ]; then
        "$RESET" -n "$1" "$2"
    fi
}

check_rom "$1"
[ "$1" = boot ] || exit 0
if [ "$variant" = v24 ]; then
    wifi_config
    echo 'v24 已内置，跳过重复挂载与后台服务'
    exit 0
fi
apply_files
wifi_config
set_default ro.config.media_vol_steps 150
set_default ro.miui.cust_model 'OPPO Pad4 Pro'
set_default ro.product.marketname 'OPPO Pad4 Pro'
set_default vendor.oplus.caihong.serialno "$(getprop ro.boot.serialno)"
"$RESET" -n sys.opd2409.module 1
trap - EXIT
echo 'v4 模块挂载完成'
