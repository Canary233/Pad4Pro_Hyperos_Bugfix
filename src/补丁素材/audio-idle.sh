#!/system/bin/sh
# Sourced by the v4 panel monitor. Check only after the existing timer wakes.
adsp_next=0
adsp_candidate=
adsp_cooldown=0

# Only the paired speaker playback / feedback route is covered. Verify both file
# descriptors again after querying the framework.
adsp_speaker_pair() {
    local fd rx= tx=
    for fd in /proc/"$1"/fd/*; do
        if [ "$fd" -ef /dev/snd/pcmC0D16p ]; then
            rx=${fd##*/}
        elif [ "$fd" -ef /dev/snd/pcmC0D17c ]; then
            tx=${fd##*/}
        fi
    done
    [ -n "$rx" ] && [ -n "$tx" ] || return 1
    adsp_pair="$1:$rx:$tx"
}

adsp_clock_vote() {
    local line clocks=0 latency=0 blocked=0
    while IFS= read -r line; do
        case "$line" in
            sleep_mode_reason=*Latency_RSTR*Clocks_Vote_XO*) blocked=1 ;;
            clocks=*lpass_core_cc_ext_if1_ibit_clk*lpass_core_cc_pcmoe_clk*) clocks=1 ;;
            *'latency_normal=40(AUD_20001000)') latency=1 ;;
        esac
    done 2>/dev/null < /proc/subsys_sleepmon/adsp_compact
    [ "$blocked:$clocks:$latency" = 1:1:1 ]
}

# Read the complete dumps with bounded timeouts, without retaining app details.
adsp_idle() (
    set -o pipefail
    timeout 4 dumpsys audio 2>/dev/null | awk '
        /mAudioModeOwner: AudioModeInfo\[mMode=0, mPid=0, mUid=0, mToken=null\]/ { normal=1 }
        /AudioPlaybackConfiguration .*state:started/ || /AudioRecordingConfiguration/ { busy=1 }
        /DUMP TIMEOUT|DUMP TIMED OUT/ { busy=1 }
        END { exit !(normal && !busy) }
    ' || return 1
    timeout 4 dumpsys media.audio_policy 2>/dev/null | awk '
        /Phone state: AUDIO_MODE_NORMAL/ { normal=1 }
        /Num Active Tracks:/ { tracks++; if ($NF != "0") busy=1 }
        /DUMP TIMEOUT|DUMP TIMED OUT/ { busy=1 }
        END { exit !(normal && tracks && !busy) }
    ' || return 1
    timeout 4 dumpsys media.audio_flinger 2>/dev/null | awk '
        /^Output thread / { outputs++ }
        /^Input thread / || /^Record thread / || /DUMP TIMEOUT|DUMP TIMED OUT/ { busy=1 }
        /^  Standby:/ { if ($2 == "yes") standby++; else busy=1 }
        END { exit !(outputs == 6 && standby == outputs && !busy) }
    '
)

adsp_check() {
    local pid panel adsp_pair observed previous=$adsp_candidate
    adsp_candidate=
    pid=$(getprop init.svc_debug_pid.vendor.audio-hal-aidl)
    case "$pid" in ''|*[!0-9]*) return ;; esac
    adsp_speaker_pair "$pid" && adsp_clock_vote && adsp_idle || return
    read -r panel < "$PANEL_DPMS" && [ "$panel" = Off ] || return
    [ "$(getprop init.svc_debug_pid.vendor.audio-hal-aidl)" = "$pid" ] || return
    observed=$adsp_pair
    adsp_speaker_pair "$pid" && [ "$adsp_pair" = "$observed" ] && adsp_clock_vote || return
    if [ "$previous" != "$observed" ]; then
        adsp_candidate=$observed
        return
    fi
    adsp_cooldown=$((now + 3600))
    if setprop ctl.restart vendor.audio-hal-aidl; then
        log -t OPD2409Audio "Recovering idle speaker route $observed"
    else
        log -t OPD2409Audio 'Audio HAL restart request failed'
    fi
}

adsp_tick() {
    if [ "$1" != Off ]; then
        adsp_next=0
        adsp_candidate=
    elif [ "$adsp_next" = 0 ]; then
        adsp_next=$((now + 90))
    elif [ "$now" -ge "$adsp_next" ] && [ "$now" -ge "$adsp_cooldown" ]; then
        adsp_next=$((now + 90))
        adsp_check
    fi
    return 0
}
