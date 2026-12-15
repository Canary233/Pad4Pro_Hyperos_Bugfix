#!/system/bin/sh
MODDIR=${0%/*}
[ "$(getprop sys.opd2409.module)" = 1 ] || exit 0
/system/bin/sh "$MODDIR/start.sh" </dev/null >> "$MODDIR/boot.log" 2>&1 &
