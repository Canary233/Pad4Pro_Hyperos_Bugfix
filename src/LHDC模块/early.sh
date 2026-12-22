#!/system/bin/sh
set -eu
MODDIR=${0%/*}
BB=/data/adb/ksu/bin/busybox
SRC="$MODDIR/payload/vendor/btfix/libbluetooth_jni.so"
DST=/vendor/btfix/libbluetooth_jni.so
APEX=/apex/com.android.bt/lib64/libbluetooth_jni.so
FIXED=761f17af835a42cfb4ecd1c830d3d671bec3cfa29e580a887e08b602c08054e3
INPUTS='7a7820d581a73e6de23ab8db5907bd11d2f7ac477f588e58eb0f34483cae42c0 30f70d74a1f3760da3720c16a744b9a9fb79889914337daeaf7f6153e2254458 b2a49a3133d2fa9c11b1cb49e47c845f0692de3904f516e9841a536e566964a6 f8936f1d1d0f47765bcd5b3767a4547ba1a09d7af76b0276fd3f5408bbef8535'

fail() {
    echo "停止加载 $*" >&2
    exit 1
}

check() {
    [ "$(getprop ro.boot.prjname)" = 24924 ] || fail '项目号不符'
    [ "$(getprop ro.build.version.incremental)" = OS4.0.6.0.XPYCNXM ] || fail '系统版本不符'
    [ -f "$SRC" ] || fail '模块内缺少 LHDC JNI'
    local sha current
    sha=$(sha256sum "$SRC" | awk '{print $1}')
    [ "$sha" = "$FIXED" ] || fail '模块内 LHDC JNI 指纹不符'
    current=$(sha256sum "$DST" 2>/dev/null | awk '{print $1}' || true)
    [ -z "$current" ] || {
        [ "$current" = "$FIXED" ] || case " $INPUTS " in *" $current "*) ;; *) fail '系统内 Bluetooth JNI 版本未知' ;; esac
    }
    echo '系统校验通过，LHDC JNI 版本可适配'
}

mount_file() {
    local source=$1 target=$2
    chcon u:object_r:system_lib_file:s0 "$source"
    "$BB" mount --bind "$source" "$target"
    "$BB" mount -o remount,bind,ro "$target"
    [ "$source" -ef "$target" ] || fail "挂载回读异常 $target"
    echo "已挂载 $target"
}

check
[ "$1" = boot ] || exit 0
mount_file "$SRC" "$DST"

# The author ROM's btfix.rc normally performs this second bind. Keep a bounded
# fallback here so the standalone module also works when that rc races boot.
i=0
while [ ! -f "$APEX" ] && [ "$i" -lt 60 ]; do
    sleep 1
    i=$((i + 1))
done
if [ -f "$APEX" ]; then
    mount_file "$SRC" "$APEX"
else
    echo 'Bluetooth APEX 尚未出现，保留作者 btfix.rc 处理'
fi
echo 'LHDC v5 软件编码模块加载完成'
