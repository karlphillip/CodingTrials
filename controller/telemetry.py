"""Opt-in device observations. Keep the existing memory sample layout intact."""

import math
from pathlib import Path
import platform
import shutil
import subprocess
import time

from .core.runner import Memory


def available_ram():
    if "microsoft" in platform.release().lower():
        # /proc/meminfo in WSL describes the guest. Ask Windows for physical RAM.
        tool = shutil.which("node.exe")
        if not tool:
            return None
        command = [tool, "-p", "require('node:os').freemem()"]
        out = subprocess.run(command, capture_output=True, timeout=3, check=True)
        return int(out.stdout) // (1024*1024)
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return None


def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) and n >= 0 else None
    except ValueError:
        return None


class Device(Memory):
    def __init__(self, selection, start):
        super().__init__(selection, start)
        self.observations = []
        self.reason = None  # RAM remains observable even without a GPU utility.

    def sample(self):
        ram = used = total = temp = watts = None
        try:
            ram = available_ram()
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        if self.tool:
            try:
                result = subprocess.run(
                    [self.tool, "-i", self.device,
                     "--query-gpu=memory.used,memory.total,temperature.gpu,power.draw",
                     "--format=csv,noheader,nounits"],
                    check=True, capture_output=True, text=True, timeout=4)
                used, total, temp, watts = map(number, result.stdout.strip().split(","))
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        at = round(time.monotonic() - self.start, 4)
        if used is not None and total and used <= total:
            self.values.append([at, int(used), int(total)])
        self.observations.append(dict(at_s=at, available_ram_mib=ram, gpu_c=temp, gpu_w=watts))

    def poll(self):
        while not self.stop.is_set():
            self.sample()
            self.stop.wait(5)

    def data(self):
        return dict(super().data(), reason=None if self.values else "unavailable",
                    observations=self.observations.copy())


def summary(sessions):
    samples = [v for session in sessions.values() for v in session["gpu"]["observations"]]
    ram = [v["available_ram_mib"] for v in samples if v["available_ram_mib"] is not None]
    temp = [v["gpu_c"] for v in samples if v["gpu_c"] is not None]
    power = [v["gpu_w"] for v in samples if v["gpu_w"] is not None]
    seconds = joules = 0
    for session in sessions.values():
        group = session["gpu"]["observations"]
        for a, b in zip(group, group[1:]):
            dt = b["at_s"] - a["at_s"]
            if 0 < dt <= 10 and a["gpu_w"] is not None and b["gpu_w"] is not None:
                seconds += dt
                joules += dt * (a["gpu_w"] + b["gpu_w"]) / 2
    return dict(samples=len(samples), ram_samples=len(ram), temperature_samples=len(temp),
                power_samples=len(power), min_available_ram_mib=min(ram, default=None),
                peak_gpu_c=max(temp, default=None), peak_gpu_w=max(power, default=None),
                observed_s=round(seconds, 3), estimated_gpu_wh=round(joules/3600, 4) if seconds else None)
