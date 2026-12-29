#!/usr/bin/env bash
#
# fix-wifi.sh -- stop brcmfmac firmware control-path hangs (-110 / ETIMEDOUT)
# on a Raspberry Pi CM5. Self-contained: copy this one file to the Pi.
#
#   sudo ./fix-wifi.sh              apply, activate driver change now
#   sudo ./fix-wifi.sh --defer      apply, activate at next reboot (safest remotely)
#   sudo ./fix-wifi.sh --verify     check current state, change nothing
#   sudo ./fix-wifi.sh --help       show this usage
#
# Fix 1: roamoff=1  -- hand roaming from the Wi-Fi firmware to wpa_supplicant.
# Fix 2: powersave off -- disable Wi-Fi power management.
#
set -euo pipefail

PROFILE="${WIFI_PROFILE:-Zyxel_6357}"
IFACE=wlan0
MODCONF=/etc/modprobe.d/brcmfmac.conf
NMCONF=/etc/NetworkManager/conf.d/10-wifi-powersave-off.conf
STAMP=$(date +%Y%m%d-%H%M%S)

c_ok=$'\033[32m'; c_no=$'\033[31m'; c_b=$'\033[1m'; c_z=$'\033[0m'
say() { printf '\n%s%s%s\n' "$c_b" "$*" "$c_z"; }
ok()  { printf '  %sOK%s   %s\n' "$c_ok" "$c_z" "$*"; }
no()  { printf '  %sFAIL%s %s\n' "$c_no" "$c_z" "$*"; }

verify() {
  say "Current state"
  local r
  r=$(cat /sys/module/brcmfmac/parameters/roamoff 2>/dev/null || echo '?')
  case "$r" in
    Y|1) ok "roamoff active (=$r)" ;;
    *)   no "roamoff NOT active (=$r) -- driver reload or reboot still needed" ;;
  esac
  if [ -f "$MODCONF" ] && grep -q 'roamoff=1' "$MODCONF"; then
    ok "$MODCONF present (persists across reboot)"
  else
    no "$MODCONF missing"
  fi
  if [ -f "$NMCONF" ]; then ok "$NMCONF present"; else no "$NMCONF missing"; fi
  printf '  powersave (profile): %s\n' \
    "$(nmcli -g 802-11-wireless.powersave connection show "$PROFILE" 2>/dev/null || echo '?')"
  printf '  %s: %s\n' "$IFACE" \
    "$(ip -4 -brief addr show "$IFACE" 2>/dev/null | awk '{print $2, $3}')"
  say "Recent firmware timeouts (should be empty after the fix)"
  journalctl -k -b -0 --no-pager 2>/dev/null \
    | grep -E 'brcmf.*(-110|status -110)' | tail -5 || true
  echo "  (nothing above = clean)"
}

case "${1:-}" in
  --help|-h) sed -n "3,13p" "$0" | sed "s/^# \{0,1\}//"; exit 0 ;;
  --verify)  verify; exit 0 ;;
esac
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo." >&2; exit 1; }

say "Fix 1 -- disable firmware-side roaming"
[ -f "$MODCONF" ] && { cp -a "$MODCONF" "$MODCONF.bak.$STAMP"; ok "backed up -> $MODCONF.bak.$STAMP"; }
cat > "$MODCONF" <<'EOF'
# Installed by fix-wifi.sh
# The AP band-steers across several BSSIDs (2.4 + 5 GHz). Letting the Wi-Fi
# firmware make roaming decisions between them triggers control-path hangs
# (brcmf_proto_bcdc_query_dcmd ... failed w/status -110). roamoff=1 moves
# roaming to wpa_supplicant, which does not wedge the chip.
options brcmfmac roamoff=1
EOF
ok "wrote $MODCONF"

say "Fix 2 -- disable Wi-Fi power saving"
[ -f "$NMCONF" ] && { cp -a "$NMCONF" "$NMCONF.bak.$STAMP"; ok "backed up -> $NMCONF.bak.$STAMP"; }
cat > "$NMCONF" <<'EOF'
# Installed by fix-wifi.sh
# Kernel log showed "brcmf_cfg80211_set_power_mgmt: power save enabled".
# 2 = disable. Power save is a known cause of Broadcom SDIO unresponsiveness.
[connection]
wifi.powersave = 2
EOF
ok "wrote $NMCONF"

# Also pin it on the saved profile, so it applies even if conf.d is overridden.
if nmcli -t -f NAME connection show 2>/dev/null | grep -qx "$PROFILE"; then
  nmcli connection modify "$PROFILE" 802-11-wireless.powersave 2 && \
    ok "set powersave=2 on profile '$PROFILE'"
else
  no "profile '$PROFILE' not found -- set WIFI_PROFILE=<name> and rerun (configs still applied)"
fi

say "Reloading NetworkManager"
systemctl restart NetworkManager
ok "NetworkManager restarted"

if [ "${1:-}" = "--defer" ]; then
  say "Deferred"
  echo "  Configs are in place. roamoff activates at the next reboot."
  verify; exit 0
fi

say "Activating roamoff (driver reload)"
# Run detached: the reload drops wlan0, so if you are SSH'd in over Wi-Fi your
# connection dies mid-command. systemd-run lets it finish regardless.
systemd-run --unit=wifi-roamoff-reload --collect --no-block \
  /bin/bash -c '
    set -x
    systemctl stop wpa_supplicant
    ip link set wlan0 down 2>/dev/null || true
    modprobe -r brcmfmac_cyw brcmfmac brcmutil
    sleep 3
    modprobe brcmfmac
    systemctl start wpa_supplicant
    sleep 5
    nmcli radio wifi on || true
    nmcli connection up "'"$PROFILE"'" || true
  ' >/dev/null 2>&1
ok "reload dispatched as wifi-roamoff-reload.service (survives an SSH drop)"
echo "  Wi-Fi will drop for roughly 30-45 seconds."
echo
echo "  Watch it:    journalctl -u wifi-roamoff-reload -f"
echo "  Then verify: sudo $0 --verify"
