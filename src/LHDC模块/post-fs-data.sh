#!/system/bin/sh
MODDIR=${0%/*}
umask 077
/system/bin/sh "$MODDIR/early.sh" boot > "$MODDIR/boot.log" 2>&1
