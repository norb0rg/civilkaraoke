# fix-wifi.sh

A repair script for Wi-Fi chip hangs on this Pi (Broadcom `brcmfmac`, kernel log errors with `-110`, timed out).
**Not applied, and not needed now** (checked 2026-12-29): no `-110` hangs, and power saving is already off through
`/etc/NetworkManager/conf.d/wifi-powersave-off.conf`.

Use it only if the `-110` hangs come back. It does two things, with sudo, keeping backups:

1. **Roaming off in the chip** (`roamoff=1` in `/etc/modprobe.d/brcmfmac.conf`): wpa_supplicant decides when to
   change access point instead of the chip. This is the part that is not in place.
2. **Wi-Fi power saving off** (NetworkManager): already done in another way.

Then it restarts NetworkManager and reloads the Wi-Fi driver, so Wi-Fi drops for about 30-45 s.

    bash docs/fix-wifi.sh --verify   # only shows the state and recent hangs, changes nothing
    bash docs/fix-wifi.sh --defer    # writes the settings; roaming takes effect at the next reboot (safer over Wi-Fi)
    bash docs/fix-wifi.sh            # writes them and reloads the driver now
