#!/usr/bin/env python3
import time
from hailo_platform import Device

HAILO_WARN = 85.0   # our margin; firmware throttles ~104 °C
CM5_WARN   = 80.0   # matches temp_limit=80

def cm5_temp():
    with open("/sys/class/thermal/thermal_zone0/temp") as f:
        return int(f.read()) / 1000

def fan_rpm():
    import glob
    p = glob.glob("/sys/devices/platform/cooling_fan/hwmon/hwmon*/fan1_input")
    return int(open(p[0]).read()) if p else -1

dev = Device()
while True:
    t = dev.control.get_chip_temperature()
    h = max(t.ts0_temperature, t.ts1_temperature)
    c = cm5_temp()
    warn = []
    if h >= HAILO_WARN: warn.append("HAILO HOT")
    if c >= CM5_WARN:   warn.append("CM5 HOT")
    print(f"{time.strftime('%H:%M:%S')}  Hailo {h:5.1f}°C   CM5 {c:5.1f}°C   "
          f"Fan {fan_rpm():5d} rpm  {'  '.join(warn)}", flush=True)
    time.sleep(2)
