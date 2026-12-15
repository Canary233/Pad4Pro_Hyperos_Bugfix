#!/system/bin/sh
cd "${0%/*}" || exit 1
check_process() {
    local name=$1 target=$2 pid path seen=0 inode
    inode=$(stat -Lc %i "$target") || return 1
    for pid in $(pidof "$name"); do
        path=/proc/$pid/root$target
        if [ ! "$path" -ef "$target" ]; then
            echo "$name 进程读取的文件与模块不一致"
            failed=1
            return
        fi
        if awk -v path="$target" -v ino="$inode" '$6 == path && $5 == ino { found=1 } END {exit !found}' /proc/$pid/maps; then
            echo "$name 已映射修补文件"
            seen=1
        fi
    done
    [ "$seen" = 1 ] || echo "$name 暂未检测到文件映射"
}

check_wifi() {
    local dms factory current
    # PEACH_V2 prints the six DMS octets in reverse order. Compare the factory
    # value separately because an individual network may use a private address.
    dms=$(awk -F '[][]' '/Received DMS MAC:/ {for(i=1;i<=NF;i++) if(split($i,a,":")==6)
        mac=a[6] ":" a[5] ":" a[4] ":" a[3] ":" a[2] ":" a[1]} END {print tolower(mac)}' /data/adb/ksu/log/dmesg.log 2>/dev/null)
    factory=$(dumpsys wifi | awk -F= '/wifi_sta_factory_mac_address=/ {print tolower($2)}')
    current=$(cat /sys/class/net/wlan0/address 2>/dev/null)
    if [ -z "$factory" ] || [ -z "$dms" ]; then
        echo 'Wi-Fi 出厂地址暂时无法核对'
    elif [ "$factory" != "$dms" ]; then
        echo 'Wi-Fi 出厂地址与本机 DMS 不一致'
        failed=1
    elif [ "$current" = "$factory" ]; then
        echo 'Wi-Fi 出厂地址、DMS 与 wlan0 一致'
    else
        echo 'Wi-Fi 出厂地址与 DMS 一致，当前接口另用地址或未启用'
    fi
}

failed=0
echo 'OPD2409 · Canary233'
if [ -f boot.log ]; then
    tail -n 20 boot.log
else
    echo '等待完整重启'
fi
if [ "$(getprop sys.opd2409.module)" = 1 ]; then
    if [ "$(getprop sys.opd2409.initrc)" != 1 ]; then
        echo '未检测到 initrc。请检查 KernelSU 早期加载并完整重启。'
    fi
    for file in payload/vendor/bin/thermal_guard.sh payload/vendor/etc/seccomp_policy/*.policy \
                payload/vendor/etc/*.xml payload/odm/firmware/wireless_pen/*/*.bin; do
        if [ ! "$file" -ef "${file#payload}" ]; then
            echo "挂载异常 ${file#payload}"
            failed=1
        fi
    done
    if read -r pid < /dev/opd2409_pen/pid && kill -0 "$pid" 2>/dev/null; then
        echo '触笔与 WLAN 服务运行中'
    else
        echo '触笔与 WLAN 服务未运行'
    fi
    if [ ! /vendor/btfix/libbluetooth_jni.so -ef /apex/com.android.bt/lib64/libbluetooth_jni.so ]; then
        echo '蓝牙 APEX 文件不一致'
        failed=1
    fi
    check_process com.android.bluetooth /apex/com.android.bt/lib64/libbluetooth_jni.so
    check_process com.miui.analytics /product/app/AnalyticsCore/AnalyticsCore.apk
    check_process com.milink.crossdeviceservice /product/app/MiLinkOS4Cn/MiLinkOS4Cn.apk
    check_process com.miui.securitycore /product/app/SecurityCoreAdd/SecurityCoreAdd.apk
fi
check_wifi
echo "媒体档数 $(getprop ro.config.media_vol_steps)"
echo "关于本机 $(getprop ro.miui.cust_model)"
echo "Millet $(getprop init.svc.millet_monitor)  iorapd $(getprop init.svc.iorapd)"
exit "$failed"
