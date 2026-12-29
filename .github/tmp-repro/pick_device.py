#!/usr/bin/env python3
"""挑模拟器:最新 iOS 里的 iPhone Pro(没有就任意 iPhone)。输出 udid<TAB>说明。"""
import json
import re
import subprocess
import sys

data = json.loads(subprocess.check_output(
    ["xcrun", "simctl", "list", "devices", "available", "-j"]))
found = []
for runtime, devices in data["devices"].items():
    match = re.search(r"iOS-(\d+)-(\d+)", runtime)
    if not match:
        continue
    version = (int(match[1]), int(match[2]))
    for device in devices:
        name = device["name"]
        if name.startswith("iPhone"):
            found.append(((version, "Pro" in name and "Max" not in name, name),
                          device["udid"], f"{name} iOS {version[0]}.{version[1]}"))
if not found:
    sys.exit("没有可用的 iPhone 模拟器")
_, udid, label = max(found)
print(f"{udid}\t{label}")
