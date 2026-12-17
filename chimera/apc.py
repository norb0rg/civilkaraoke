"""The APC Key 25 mk2 (or any MIDI keyboard) plugged into the Pi, passed on to the browser.

Reads the keyboard's raw MIDI ports (/dev/snd/midiC<card>D0, found by name in /proc/asound/cards, so the card number may
change; the APC has two ports on that device: subdevice 0 "Keys" and 1 "Control", picked with the control device's
prefer-subdevice call before each open), and hands every note and knob turn to each page that listens on /karaoke/api/midi (server-sent events). The page
on the PC then plays Chimera with it, as if the keyboard were plugged into the PC. Unplugging and plugging in again is
picked up within two seconds. Nothing is read while no page listens.

What the APC sends (see ~/Documents/APC Key 25): piano keys = notes 48-72 on the Keys port (channel 1 here, 2 in the old
dump), the 8x5 pads = notes 0-39, the buttons = notes 64-98 and the 8 knobs = control change 48-55 on the Control port.
Every message carries its port ("keys" or "control"), since key and button notes overlap on channel 1."""
import fcntl
import json
import os
import queue
import re
import struct
import threading
import time
from pathlib import Path

PREFER_SUBDEVICE = 0x40045542   # SNDRV_CTL_IOCTL_RAWMIDI_PREFER_SUBDEVICE, _IOW('U', 0x42, int)
PORTS = ("keys", "control")      # the APC's subdevices 0 and 1
NAMES = ("APC Key 25",)          # parts of the card name to look for; any keyboard named here is used

listeners = set()                # one queue per listening page
lock = threading.Lock()
state = {"device": None, "name": None}
reader = None


def find():
    """(device path, card name) of the first matching MIDI device, or (None, None). Its card's control device sits next
    to it as controlC<card>."""
    try:
        cards = Path("/proc/asound/cards").read_text()
    except OSError:
        return None, None
    for number, name in re.findall(r"^\s*(\d+)\s+\[[^\]]*\]:\s*(.+)$", cards, re.M):
        if any(n.lower() in name.lower() for n in NAMES):
            device = f"/dev/snd/midiC{number}D0"
            if os.path.exists(device):
                return device, name.split(" - ")[-1].strip()
    return None, None


def publish(event):
    with lock:
        for q in list(listeners):
            try:
                q.put_nowait(event)
            except queue.Full:            # a page that stopped reading: it is dropped when its stream ends
                pass


def messages(data, status=0):
    """MIDI messages from raw bytes (running status kept). Gives (events, status to carry on with)."""
    out, i = [], 0
    while i < len(data):
        b = data[i]
        if b >= 0xF8:                     # clock and other real-time bytes: one byte, ignored
            i += 1; continue
        if b >= 0xF0:                     # system exclusive and the like: skip to the next status byte
            i += 1
            while i < len(data) and data[i] < 0x80:
                i += 1
            status = 0; continue
        if b >= 0x80:
            status = b; i += 1
        if not status:
            i += 1; continue
        need = 1 if status & 0xF0 in (0xC0, 0xD0) else 2
        if i + need > len(data):
            break                         # the rest comes with the next read
        a, v = data[i], data[i + 1] if need == 2 else 0
        i += need
        kind, ch = status & 0xF0, (status & 0x0F) + 1
        if kind == 0x90 and v > 0:
            out.append({"type": "on", "note": a, "velocity": v, "channel": ch})
        elif kind == 0x80 or kind == 0x90:
            out.append({"type": "off", "note": a, "channel": ch})
        elif kind == 0xB0:
            out.append({"type": "cc", "control": a, "value": v, "channel": ch})
        elif kind == 0xE0:
            out.append({"type": "bend", "value": (v << 7 | a) - 8192, "channel": ch})
    return out, status


def open_ports(device):
    """{fd: port name} for each of the device's ports that opens (a keyboard with one port just gives "keys")."""
    control = re.sub(r"midiC(\d+)D\d+$", r"controlC\1", device)
    fds = {}
    ctl = os.open(control, os.O_RDWR)
    try:
        for sub, port in enumerate(PORTS):
            fcntl.ioctl(ctl, PREFER_SUBDEVICE, struct.pack("i", sub))
            try:
                fd = os.open(device, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                if not fds:
                    raise
                break
            fds[fd] = port
    finally:
        os.close(ctl)
    return fds


def run():
    """Reads while anyone listens; looks for the keyboard again when it is unplugged."""
    global reader
    while True:
        with lock:
            if not listeners:
                reader = None
                state.update(device=None, name=None)
                return
        device, name = find()
        if not device:
            if state["device"]:
                state.update(device=None, name=None); publish({"type": "status", "device": None})
            time.sleep(2); continue
        try:
            fds = open_ports(device)
        except OSError as e:
            publish({"type": "status", "device": None, "error": f"{name}: {e.strerror}"})
            time.sleep(2); continue
        state.update(device=device, name=name); publish({"type": "status", "device": name})
        status = {fd: 0 for fd in fds}
        try:
            import select
            while True:
                with lock:
                    if not listeners:
                        break
                ready, _, _ = select.select(list(fds), [], [], 1)
                gone = False
                for fd in ready:
                    data = os.read(fd, 256)
                    if not data:
                        gone = True; break
                    events, status[fd] = messages(data, status[fd])
                    for e in events:
                        e["port"] = fds[fd]
                        publish(e)
                if gone:
                    break
        except OSError:                   # unplugged
            pass
        finally:
            for fd in fds:
                os.close(fd)
        state.update(device=None, name=None); publish({"type": "status", "device": None})


def stream(h):
    """Server-sent events to one page until it goes away: first the keyboard's status, then every message."""
    global reader
    q = queue.Queue(maxsize=2000)
    with lock:
        listeners.add(q)
        if reader is None or not reader.is_alive():
            reader = threading.Thread(target=run, daemon=True); reader.start()
    h.send_response(200)
    h.send_header("Content-Type", "text/event-stream")
    h.send_header("Cache-Control", "no-cache")
    h.send_header("X-Accel-Buffering", "no")
    h.end_headers()
    h.close_connection = True
    try:
        device, name = find()
        h.wfile.write(f"data: {json.dumps({'type': 'status', 'device': name})}\n\n".encode()); h.wfile.flush()
        while True:
            try:
                e = q.get(timeout=15)
                h.wfile.write(f"data: {json.dumps(e)}\n\n".encode())
            except queue.Empty:
                h.wfile.write(b": still here\n\n")       # keeps the connection open and finds closed pages
            h.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass
    finally:
        with lock:
            listeners.discard(q)
