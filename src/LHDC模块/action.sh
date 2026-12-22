#!/system/bin/sh
MODDIR=${0%/*}
failed=0
echo 'OPPO Pad4Pro · Canary233 LHDC v5'
if [ -f "$MODDIR/boot.log" ]; then
    tail -n 20 "$MODDIR/boot.log"
else
    echo '等待完整重启'
fi
for target in /vendor/btfix/libbluetooth_jni.so /apex/com.android.bt/lib64/libbluetooth_jni.so; do
    if [ ! -f "$target" ]; then
        echo "未找到 $target"
        failed=1
        continue
    fi
    sha=$(sha256sum "$target" 2>/dev/null | awk '{print $1}')
    if [ "$sha" = 761f17af835a42cfb4ecd1c830d3d671bec3cfa29e580a887e08b602c08054e3 ]; then
        echo "$target 已加载 LHDC 修复"
    else
        echo "$target 指纹不符：$sha"
        failed=1
    fi
done
if pidof com.android.bluetooth >/dev/null 2>&1; then
    echo 'Bluetooth 服务运行中'
else
    echo 'Bluetooth 服务未运行'
    failed=1
fi
exit "$failed"
