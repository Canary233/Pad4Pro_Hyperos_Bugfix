# Use the existing timer. Ignore other PCI devices and driver-specific overrides.
WLAN_PCI=/sys/devices/platform/soc/1c00000.pcie/pci0000:00/0000:00:00.0/0000:01:00.0
PANEL=/sys/devices/platform/soc/ae00000.qcom,mdss_mdp/drm/card0/card0-DSI-1/dpms
sync_wifi_idle_delay() {
  local panel delay vendor device target
  read -r panel 2>/dev/null < "$PANEL" || return
  case "$panel" in
    Off) target=200 ;;
    On)  target=500 ;;
    *)   return ;;
  esac
  read -r delay 2>/dev/null < "$WLAN_PCI/power/autosuspend_delay_ms" || return
  case "$panel:$delay" in Off:500|On:200) ;; *) return ;; esac
  read -r vendor 2>/dev/null < "$WLAN_PCI/vendor" || return
  read -r device 2>/dev/null < "$WLAN_PCI/device" || return
  [ "$vendor:$device" = 0x17cb:0x110e ] || return
  printf '%s\n' "$target" 2>/dev/null > "$WLAN_PCI/power/autosuspend_delay_ms"
}

