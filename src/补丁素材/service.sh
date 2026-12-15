#!/system/bin/sh
set -u
umask 022
PRESENT=/sys/class/oplus_wireless/pencil/present
PEN_MODE=/proc/touchpanel/pencil_connected
PANEL_DPMS=/sys/class/drm/card0-DSI-1/dpms
PEN_ICON_PROPERTY=persist.bluetooth.spechid
QUICK_NOTE_MASK=/proc/touchpanel/double_tap_enable_indep
QUICK_NOTE_WAKE=/proc/touchpanel/double_tap_enable
QUICK_NOTE_COORD=/proc/touchpanel/coordinate
QUICK_NOTE_SETTING=stylus_quick_note_screen_off
DT2W_SERVICE=dt2w_fix
PEN_GESTURE_BIT=$((1 << 18))
state=/dev/oppo_pencil
marker=$state/run
marker_new=$state/run.new
dock_ready=$state/dock-ready
DT2W_LEASE=$state/dt2w
PENCIL_PROJECT=${1:-}

[ "$(getprop ro.build.version.incremental)" = OS4.0.6.0.XPYCNXM ] || exit 0
[ -w "$PEN_MODE" ] && [ -r "$PANEL_DPMS" ] || exit 1

reported=
restore_mode=
scan_enabled=0
next_connect=0
next_dock_read=0
fast_scan_until=0
dock_state=unknown
last_dock_state=unknown
dock_notice_pending=0
quick_input=
note_check_at=0
note_enabled=0
event_reader=
gesture_handler=
owned_gesture_bit=0
restore_dt2w=0
gesture_done=$state/note-done
gesture_fifo=$state/touch-events
button_fifo=$state/button-events
idle_fifo=$state/idle-wait
button_reader=
button_handler=
button_device=
pen_input=

configure_pen_icon() {
    [ -z "$(getprop "$PEN_ICON_PROPERTY")" ] || return 0
    [ -f "$state/address" ] && read -r address < "$state/address" || return 1
    case "$address" in
        *[!0-9a-f:]*) return 1 ;;
        [0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f])
            setprop sys.oppo_pencil.address "$address" ;;
        *) return 1 ;;
    esac
}

switch_mode() {
    result=$(service call SurfaceFlinger 1035 i32 "$1") || return 1
    [ "$result" = 'Result: Parcel(NULL)' ]
}

restore_display() {
    [ -n "$restore_mode" ] || return 0
    if switch_mode "$restore_mode"; then
        log -t OppoPencilFix "Restored SurfaceFlinger mode $restore_mode"
        restore_mode=
    fi
}

stop_pen_scan() {
    if [ "$scan_enabled" = 1 ] && printf '0\n' > "$PEN_MODE"; then
        scan_enabled=0
    fi
}

release_pen() {
    stop_pen_scan
    restore_display
}

stop_helper() {
    rm -f "$marker"
    reported=
    setprop ctl.stop oppo_pencil_ble
}

refresh_pencil_state() {
    local uptime unused path device bus vendor product
    read -r uptime unused < /proc/uptime
    now=${uptime%%.*}
    if [ "$now" -ge "$next_dock_read" ]; then
        if read -r dock_state 2>/dev/null < "$PRESENT" &&
            { [ "$dock_state" = 0 ] || [ "$dock_state" = 1 ]; }; then
            next_dock_read=0
        else
            dock_state=unknown
            next_dock_read=$((now + 2))
        fi
    fi
    docked=$dock_state
    hid=0
    pen_input=
    [ "$docked" != 1 ] || return 0
    # Off-screen gestures use the touch controller. Only an unknown dock needs HID fallback.
    [ "${1:-}" != Off ] || [ "$docked" = unknown ] || return 0
    for path in /sys/class/input/event*; do
        if read -r device 2>/dev/null < "$path/device/name" && [ "$device" = 'OPPO Pencil 2' ] &&
            read -r bus 2>/dev/null < "$path/device/id/bustype" && [ "$bus" = 0005 ] &&
            read -r vendor 2>/dev/null < "$path/device/id/vendor" && [ "$vendor" = 330a ] &&
            read -r product 2>/dev/null < "$path/device/id/product" && [ "$product" = 0001 ]; then
            hid=1
            pen_input="/dev/input/${path##*/}"
            # The paired HID can stay connected without our GATT client during suspend.
            if [ "$docked" = unknown ]; then docked=0; fi
            break
        fi
    done
}

update_dock_notice() {
    [ "$PENCIL_PROJECT" = 24924 ] || return 0
    local attachment unused
    case "$dock_state" in
        0)
            if [ "$last_dock_state" = 1 ]; then
                fast_scan_until=$((now + 3))
            fi
            dock_notice_pending=0
            last_dock_state=0
            ;;
        1)
            if [ "$last_dock_state" != 1 ]; then
                dock_notice_pending=1
            fi
            last_dock_state=1
            ;;
    esac
    if [ "$dock_state:$1" != 1:On ]; then
        [ ! -e "$dock_ready" ] || rm -f "$dock_ready"
        return 0
    fi
    [ "$dock_notice_pending" = 1 ] || return 0
    # An earlier request may still be unwinding after the pen was removed.
    case "$(getprop init.svc.oppo_pencil_dock)" in
        running|stopping) return 0 ;;
    esac
    if read -r attachment unused < /proc/uptime &&
        printf '%s\n' "$attachment" > "$dock_ready"; then
        dock_notice_pending=0
        if ! setprop ctl.start oppo_pencil_dock; then
            rm -f "$dock_ready"
            log -t OppoPencilFix 'Unable to start Pencil 2 dock service'
        fi
    fi
}

pause_monitor() {
    # Android mksh returns 128 + SIGALRM on timeout. Fall back to sleep on I/O errors.
    if [ -p "$idle_fifo" ]; then
        read -r -t "$1" unused <> "$idle_fifo"
        [ "$?" = 142 ] && return 0
    fi
    sleep "$1"
}

wait_for_pencil_change() {
    if [ "$PENCIL_PROJECT" != 24924 ] || [ "$dock_state" = unknown ]; then
        pause_monitor 2
        return
    fi
    if [ "$dock_notice_pending" = 1 ] ||
        { [ "$dock_state" = 0 ] && [ "$scan_enabled" = 0 ] && [ "$now" -lt "$fast_scan_until" ]; }; then
        pause_monitor 0.2
        return
    fi
    # Keep display and Bluetooth binder queries on the usual cadence while idle.
    local attempt=0 present panel
    while [ "$attempt" -lt 10 ]; do
        pause_monitor 0.2
        if ! read -r present < "$PRESENT" || [ "$present" != "$dock_state" ] ||
            ! read -r panel < "$PANEL_DPMS" || [ "$panel" != On ]; then
            return
        fi
        attempt=$((attempt + 1))
    done
}

handle_pen_button() {
    local line stamp seconds fraction ms pressed=-1 panel_state
    while IFS= read -r line <&3; do
        case "$line" in
            *' SYN_DROPPED '*) pressed=-1; continue ;;
            *' EV_KEY '*KEY_F21*DOWN*|*' EV_KEY '*KEY_F21*UP*) ;;
            *) continue ;;
        esac
        stamp=${line#*\[}
        stamp=${stamp%%\]*}
        seconds=${stamp%.*}
        seconds=${seconds##* }
        fraction=${stamp#*.}
        fraction=${fraction%???}
        case "$seconds" in ''|*[!0-9]*) continue ;; esac
        case "$fraction" in [0-9][0-9][0-9]) ;; *) continue ;; esac
        # Prefix the fraction to keep leading zeroes from being read as octal.
        ms=$((seconds * 1000 + 1$fraction - 1000))
        case "$line" in
            *DOWN*) pressed=$ms ;;
            *UP*)
                if [ "$pressed" -ge 0 ] && [ "$((ms - pressed))" -ge 500 ] &&
                    read -r panel_state < "$PANEL_DPMS" && [ "$panel_state" = On ]; then
                    if timeout 4 am start --user current -p com.miui.notes \
                        -a com.miui.pad.notes.action.INSERT_OR_EDIT -t vnd.android.cursor.item/text_note \
                        -f 0x14000000 --es shortcut stylus --es scene app >/dev/null; then
                        log -t OppoPencilFix 'Requested Notes from Pencil 2 long press'
                    fi
                fi
                pressed=-1
                ;;
        esac
    done 3< "$button_fifo"
}

stop_pen_button() {
    [ -n "$button_reader" ] || return 0
    # Either process can still be waiting for the other end to open the FIFO.
    kill "$button_reader" 2>/dev/null || :
    kill "$button_handler" 2>/dev/null || :
    wait "$button_reader" 2>/dev/null || :
    wait "$button_handler" 2>/dev/null || :
    button_reader=
    button_handler=
    button_device=
}

refresh_pen_button() {
    if [ -n "$button_reader" ] && [ "$pen_input" = "$button_device" ] &&
        kill -0 "$button_reader" 2>/dev/null && kill -0 "$button_handler" 2>/dev/null; then
        return 0
    fi
    stop_pen_button
    [ -n "$pen_input" ] && [ -p "$button_fifo" ] || return 0
    (exec getevent -lt "$pen_input" > "$button_fifo" 2>/dev/null) &
    button_reader=$!
    handle_pen_button < /dev/null &
    button_handler=$!
    button_device=$pen_input
}

quick_note_requested() {
    local wake_state
    [ -n "$quick_input" ] && [ "$docked" = 0 ] || return 1
    read -r wake_state < "$QUICK_NOTE_WAKE" || return 1
    case "$wake_state" in 1|3) ;; *) return 1 ;; esac
    # Recheck on the gesture itself, even if the monitor has a cached preference.
    if [ "${1:-}" != cached ] || [ "$now" -ge "$note_check_at" ]; then
        note_enabled=$(settings --user current get system "$QUICK_NOTE_SETTING") || return 1
        note_check_at=$((now + 30))
    fi
    [ "$note_enabled" = 1 ]
}

read_gesture_mask() {
    read -r gesture_mask < "$QUICK_NOTE_MASK" || return 1
    case "$gesture_mask" in
        ''|*[!0-9a-fA-F]*) return 1 ;;
    esac
}

write_gesture_mask() {
    printf '%s\n' "$1" > "$QUICK_NOTE_MASK"
}

handle_pen_gesture() {
    local line coordinate
    # Binder shell commands must not inherit the touch event FIFO as stdin.
    while IFS= read -r line <&3; do
        case "$line" in
            *' KEY_F4 '*DOWN*)
                read -r coordinate < "$QUICK_NOTE_COORD" || continue
                [ -f "$gesture_done" ] && continue
                case "$coordinate" in
                    1,*)
                        [ "$restore_dt2w" = 1 ] || continue
                        : > "$gesture_done"
                        timeout 4 input keyevent KEYCODE_WAKEUP
                        continue
                        ;;
                    18,*) ;;
                    *) continue ;;
                esac
                refresh_pencil_state
                quick_note_requested || continue
                : > "$gesture_done"
                log -t OppoPencilFix 'Screen-off pen gesture received'
                if ! timeout 4 input keyevent KEYCODE_WAKEUP; then
                    rm -f "$gesture_done"
                    log -t OppoPencilFix 'Unable to wake display for Quick Note'
                    continue
                fi
                if timeout 4 am start --user current -p com.miui.notes \
                    -a com.miui.pad.notes.action.INSERT_OR_EDIT -t vnd.android.cursor.item/text_note \
                    -f 0x14000000 --es shortcut stylus --es scene off_screen \
                    --ez StartActivityWhenLocked true >/dev/null; then
                    log -t OppoPencilFix 'Requested Notes screen-off editor'
                else
                    log -t OppoPencilFix 'Unable to start Notes'
                fi
                ;;
        esac
    done 3< "$gesture_fifo"
}

arm_quick_note() {
    local gesture_mask svc tries=0 rearm=0
    [ -f "$gesture_done" ] && return 0
    if [ -n "$event_reader" ]; then
        if ! kill -0 "$event_reader" 2>/dev/null || ! kill -0 "$gesture_handler" 2>/dev/null; then
            disarm_quick_note
        elif [ "$scan_enabled" = 1 ] && read_gesture_mask &&
            [ "$((0x$gesture_mask & PEN_GESTURE_BIT))" != 0 ]; then
            return 0
        fi
    fi
    svc=$(getprop "init.svc.$DT2W_SERVICE")
    if [ "$svc" = running ]; then
        # The port's double-tap service rewrites the entire mask. Hand it back on resume.
        (umask 077; : > "$DT2W_LEASE") || return 1
        restore_dt2w=1
        setprop ctl.stop "$DT2W_SERVICE" || return 1
        while [ "$(getprop "init.svc.$DT2W_SERVICE")" != stopped ]; do
            [ "$tries" -lt 10 ] || return 1
            tries=$((tries + 1))
            sleep 0.1
        done
    elif [ -n "$svc" ] && { [ "$svc" != stopped ] || [ "$restore_dt2w" != 1 ]; }; then
        return 1
    fi
    read_gesture_mask || return 1
    if [ "$((0x$gesture_mask & PEN_GESTURE_BIT))" = 0 ]; then
        write_gesture_mask "$((0x$gesture_mask | PEN_GESTURE_BIT))" || return 1
        owned_gesture_bit=1
        rearm=1
    fi
    if [ -z "$event_reader" ]; then
        getevent -lt "$quick_input" > "$gesture_fifo" &
        event_reader=$!
        handle_pen_gesture < /dev/null &
        gesture_handler=$!
        rearm=1
    fi
    if [ "$rearm" = 1 ]; then
        # Reapply pen mode while suspended because the touch controller may reset its scan on blanking.
        printf '5\n' > "$PEN_MODE" || return 1
        scan_enabled=1
        log -t OppoPencilFix 'Armed screen-off pen gesture'
    fi
}

disarm_quick_note() {
    local gesture_mask
    if [ -n "$event_reader" ]; then
        kill "$event_reader" 2>/dev/null || :
        wait "$event_reader" 2>/dev/null || :
        wait "$gesture_handler" 2>/dev/null || :
        event_reader=
        gesture_handler=
    fi
    if [ "$owned_gesture_bit" = 1 ] && read_gesture_mask &&
        write_gesture_mask "$((0x$gesture_mask & ~PEN_GESTURE_BIT))"; then
        owned_gesture_bit=0
    fi
    if [ "$restore_dt2w" = 1 ] && setprop ctl.start "$DT2W_SERVICE"; then
        rm -f "$DT2W_LEASE"
        restore_dt2w=0
    fi
    rm -f "$gesture_done"
}

cleanup() {
    stop_pen_button
    disarm_quick_note
    release_pen
    stop_helper
    rm -f "$marker_new" "$dock_ready" "$gesture_fifo" "$button_fifo" "$idle_fifo"
}
trap cleanup EXIT
trap 'exit 0' TERM INT HUP

if [ -f "$DT2W_LEASE" ]; then
    restore_dt2w=1
    disarm_quick_note
fi
rm -f "$marker" "$marker_new" "$dock_ready" "$gesture_fifo" "$button_fifo" "$idle_fifo"
(umask 077; mkfifo "$idle_fifo") || log -t OppoPencilFix 'Using sleep for the monitor timer'
(umask 077; mkfifo "$button_fifo") || log -t OppoPencilFix 'Unable to create pen button event pipe'

report_dock_state() {
    [ "$docked" = 0 ] || [ "$docked" = 1 ] || return 1
    printf '%s\n' "$docked" > "$marker_new" && mv -f "$marker_new" "$marker" || return 1
    reported=$docked
}

start_ble_helper() {
    if [ "$ble_state" != running ] && [ "$now" -ge "$next_connect" ] && report_dock_state; then
        setprop ctl.start oppo_pencil_ble
        next_connect=$((now + 15))
    fi
}

if [ -w "$QUICK_NOTE_MASK" ] && [ -r "$QUICK_NOTE_COORD" ]; then
    for file in /sys/class/input/event*/device/name; do
        if read -r device < "$file" 2>/dev/null && [ "$device" = touchpanel ]; then
            event=${file%/device/name}
            quick_input="/dev/input/${event##*/}"
            break
        fi
    done
    if [ -n "$quick_input" ] && ! (umask 077; mkfifo "$gesture_fifo"); then
        quick_input=
    fi
fi

while :; do
    if ! read -r panel_state < "$PANEL_DPMS" || [ "$panel_state" != On ]; then
        refresh_pencil_state Off
        [ "$dock_state" = "$last_dock_state" ] || note_check_at=0
        update_dock_notice Off
        stop_pen_button
        [ ! -f "$marker" ] || stop_helper
        if [ "$panel_state" = Off ] && quick_note_requested cached && arm_quick_note; then
            :
        else
            if [ -n "$event_reader" ] || [ "$owned_gesture_bit" = 1 ] || [ "$restore_dt2w" = 1 ]; then
                disarm_quick_note
            fi
            stop_pen_scan
        fi
        next_connect=0
        pause_monitor 2
        continue
    fi

    note_check_at=0
    if [ -n "$event_reader" ] || [ "$owned_gesture_bit" = 1 ] || [ "$restore_dt2w" = 1 ]; then
        disarm_quick_note
    fi

    refresh_pencil_state
    update_dock_notice On
    configure_pen_icon
    ble_state=$(getprop init.svc.oppo_pencil_ble)
    if [ "$ble_state" = stopped ] && [ -f "$marker" ]; then
        rm -f "$marker"
        reported=
    fi
    if [ -f "$marker" ] && [ "$docked" != "$reported" ]; then
        report_dock_state || :
    fi

    if [ "$hid" = 1 ]; then
        refresh_pen_button
        if [ "$PENCIL_PROJECT" = 24924 ]; then
            start_ble_helper
        fi
        active=$(cmd display get-active-mode 0)
        case "$active" in
            *'120.00 Hz'*)
                if [ "$scan_enabled" = 0 ] && printf '5\n' > "$PEN_MODE"; then
                    scan_enabled=1
                    log -t OppoPencilFix 'Enabled touch panel pen mode 5'
                fi
                ;;
            *)
                current=$restore_mode
                if [ -z "$current" ]; then
                    current=$(dumpsys SurfaceFlinger | sed -n 's/^[[:space:]]*activeMode={id=\([0-9][0-9]*\),.*$/\1/p' | head -n 1)
                fi
                if [ -n "$current" ] && switch_mode 0; then
                    restore_mode=$current
                    log -t OppoPencilFix 'Requested 120 Hz for Pencil 2'
                fi
                ;;
        esac
        if [ "$PENCIL_PROJECT" != 24924 ] && [ "$scan_enabled" = 1 ]; then
            start_ble_helper
        fi
    else
        stop_pen_button
        release_pen
        if [ "$docked" != 1 ] || [ "$reported" != 1 ]; then
            [ ! -f "$marker" ] || stop_helper
        fi
        next_connect=0
    fi
    wait_for_pencil_change
done
