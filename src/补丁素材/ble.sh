#!/system/bin/sh
set -eu
umask 022

export CLASSPATH=/system_ext/etc/oppo-pencil/pencil-bond.jar
state=/dev/oppo_pencil
marker=$state/run

if [ ! -s "$state/address" ] && address=$(timeout 5 app_process /system/bin PencilBond address 2>/dev/null); then
    printf '%s\n' "$address" > "$state/address"
fi
[ -f "$marker" ] || exit 0
app_process /system/bin PencilBond serve "$marker" 2>&1 |
    while IFS= read -r line; do log -t OppoPencilBle "$line"; done
