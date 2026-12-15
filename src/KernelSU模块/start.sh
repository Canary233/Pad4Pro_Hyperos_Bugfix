#!/system/bin/sh
set -eu
umask 022
cd "${0%/*}"
[ "$(getprop sys.opd2409.module)" = 1 ] || exit 0
[ ! -e /system_ext/etc/init/oppo-pencil.rc ] || exit 0
# Shell helpers may read code and exchange markers, but cannot replace scripts or FIFOs.
code=/dev/opd2409_pen
state=/dev/oppo_pencil
mkdir -m 0755 "$code"
cp pen/*.jar pen/ble.sh pen/dock.sh "$code/"
chmod 0644 "$code"/*
chcon -R u:object_r:system_file:s0 "$code"
mkdir -m 0750 "$state"
chown root:shell "$state"
chcon u:object_r:shell_data_file:s0 "$state"
: > "$state/address"
chown shell:shell "$state/address"
chmod 0640 "$state/address"
chcon u:object_r:shell_data_file:s0 "$state/address"
echo '启动触笔和 WLAN 空闲管理'
echo $$ > "$code/pid"
# Binder shell commands forward stdio to system_server. Keep the private boot log
# out of those transactions. The pen service reports events through Android log.
exec /system/bin/sh "$PWD/pen/service.sh" 24924 </dev/null >/dev/null 2>&1
