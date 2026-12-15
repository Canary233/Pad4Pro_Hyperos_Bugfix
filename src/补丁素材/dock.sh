#!/system/bin/sh
set -eu

DOCK_READY=/dev/oppo_pencil/dock-ready

read -r attachment 2>/dev/null < "$DOCK_READY" || exit 0

attachment_is_current() {
    local current_attachment
    read -r current_attachment 2>/dev/null < "$DOCK_READY" && [ "$current_attachment" = "$attachment" ]
}

export CLASSPATH=/system_ext/etc/oppo-pencil/pencil-bond-battery.jar
for source in oppo standard; do
    attachment_is_current || exit 0
    result=$(timeout 5 app_process /system/bin PencilBond battery "$attachment" "$source" 2>/dev/null) || result=
    battery=$(printf '%s\n' "$result" | sed -n 's/^BatteryLevel=//p')
    case "$battery" in
        [0-9]|[1-9][0-9]|100) break ;;
    esac
    if [ "$source" = standard ]; then
        if attachment_is_current; then
            log -t OppoPencilFix 'Pencil 2 battery unavailable after two dock reads'
        fi
        exit 0
    fi
    sleep 0.3
done
# The pencil service owns the hardware checks and revokes this marker on removal or blanking.
attachment_is_current || exit 0

# These are the original BluetoothExtension values for attached and connected.
if timeout 3 am broadcast --user current --async -f 0x10000000 \
    --receiver-permission miui.permission.USE_INTERNAL_GENERAL_API \
    -a com.android.settings.stylus.STYLUS_STATE_SOC \
    -n com.miui.securitycore/com.miui.miinput.stylus.MiuiStylusReceiver \
    --ei state 4 --ei connect 2 --ei battery "$battery" --es source oppo_pencil >/dev/null; then
    log -t OppoPencilFix "Pencil 2 dock battery event sent: $battery% (live $source)"
else
    log -t OppoPencilFix 'Unable to send Pencil 2 dock battery event'
fi
