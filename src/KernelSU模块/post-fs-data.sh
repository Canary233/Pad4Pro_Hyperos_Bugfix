#!/system/bin/sh
umask 077
MODDIR=${0%/*}
exec /system/bin/sh "$MODDIR/early.sh" boot > "$MODDIR/boot.log" 2>&1
