#!/bin/bash
# Makes karaoke songs from everything on Civil Radio, quietly, on this server.
# Run as root in the folder that holds song-to-karaoke.py. Safe to run again.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run this as root."; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
[ -f "$HERE/song-to-karaoke.py" ] || { echo "Put song-to-karaoke.py in $HERE first."; exit 1; }
HOME_DIR=/var/lib/karaoke-radio
WHO=karaoke-radio

if [ "$(swapon --noheadings --show | wc -l)" = 0 ]; then
    [ "$(df --output=avail -BG / | tail -1 | tr -dc 0-9)" -ge 20 ] || { echo "Needs 20 GB of free disk."; exit 1; }
    echo "Adding 4 GB of swap"
    [ -f /swapfile ] || fallocate -l 4G /swapfile
    chmod 600 /swapfile; mkswap /swapfile >/dev/null; swapon /swapfile
    grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# a user of its own, so the job can't read the website's files and passwords
id "$WHO" >/dev/null 2>&1 || useradd --system --home-dir "$HOME_DIR" --shell /usr/sbin/nologin "$WHO"
install -d -o "$WHO" -g "$WHO" -m 755 "$HOME_DIR"
install -o "$WHO" -g "$WHO" -m 644 "$HERE/song-to-karaoke.py" "$HOME_DIR/song-to-karaoke.py"
[ -x /usr/local/bin/uv ] || curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh

echo "Installing the tools (a few minutes the first time)"
cd "$HOME_DIR"
runuser -u "$WHO" -- env HOME="$HOME_DIR" nice -n 19 /usr/local/bin/uv run song-to-karaoke.py --login

cat > /etc/systemd/system/karaoke-radio.service <<EOF
[Unit]
Description=Karaoke songs from Civil Radio
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=$WHO
WorkingDirectory=$HOME_DIR
Environment=HOME=$HOME_DIR OMP_NUM_THREADS=1 PYTHONUNBUFFERED=1
ExecStart=/usr/local/bin/uv run song-to-karaoke.py --all --model medium -o $HOME_DIR/radio-songs.txt
TimeoutStartSec=infinity
# at most one of the two cores, and only when nothing else wants it
CPUQuota=100%
CPUWeight=1
Nice=19
IOSchedulingClass=idle
# if memory runs out, this job is stopped and never the website or the radio
MemoryMax=2G
MemorySwapMax=4G
OOMScoreAdjust=1000
OOMPolicy=continue
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=$HOME_DIR
EOF
cat > /etc/systemd/system/karaoke-radio.timer <<EOF
[Unit]
Description=Look for new Civil Radio songs every night

[Timer]
OnCalendar=*-*-* 02:00
Persistent=true

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now karaoke-radio.timer
systemctl start --no-block karaoke-radio.service
echo
echo "Started. Follow it with:  journalctl -fu karaoke-radio"
echo "Stop it with:             systemctl stop karaoke-radio"
echo "Turn it off for good:     systemctl disable --now karaoke-radio.timer; systemctl stop karaoke-radio"
