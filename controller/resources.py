"""Best-effort device counters for the viewer. These never enter the run evidence."""

import json
import os
import platform
import shutil
import subprocess

from .telemetry import number

# When the model is on Windows the Linux guest sees a different CPU and RAM budget.
# Use the same Windows Node runtime as the transport, with no network or disk access.
WINDOWS_SAMPLE = """
const os = require('node:os');
function totals() {
    const times = os.cpus().map(cpu => cpu.times);
    return [times.reduce((s,t) => s+t.idle, 0),
            times.reduce((s,t) => s+Object.values(t).reduce((a,b) => a+b, 0), 0)];
}
const [idle, total] = totals();
setTimeout(() => {
    const [i, t] = totals();
    console.log(JSON.stringify([t > total ? 100*(1-(i-idle)/(t-total)) : null,
                                os.totalmem()-os.freemem(), os.totalmem()]));
}, 200);
"""


def host():
    wsl = bool(os.getenv("WSL_DISTRO_NAME")) or "microsoft" in platform.release().lower()
    if wsl and (node := shutil.which("node.exe")):
        try:
            result = subprocess.run([node, "-e", WINDOWS_SAMPLE], timeout=3, check=True,
                                    text=True, capture_output=True)
            cpu, used, total = json.loads(result.stdout)
            if 0 <= used <= total and total > 0 and 0 <= cpu <= 100:
                return "Windows", cpu, used, total
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            pass
    import psutil
    system = "WSL guest" if wsl else platform.system()
    try:
        cpu = psutil.cpu_percent(interval=0.2)
        ram = psutil.virtual_memory()
        return system, cpu, ram.total - ram.available, ram.total
    except (OSError, psutil.Error):
        return system, None, None, None


def gpu(selection):
    if selection == "off":
        return None
    tool = shutil.which("nvidia-smi") or shutil.which("nvidia-smi.exe")
    if not tool:
        return None
    device = "0" if selection == "auto" else selection
    fields = ("utilization.gpu", "memory.used", "memory.total", "temperature.gpu", "power.draw")
    try:
        result = subprocess.run([tool, "-i", device, "--query-gpu=" + ",".join(fields),
                                 "--format=csv,noheader,nounits"],
                                text=True, capture_output=True, check=True, timeout=3)
        util, used, total, temp, watts = map(number, result.stdout.strip().split(","))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if util is not None and util > 100:
        util = None
    if not total or (used is not None and used > total):
        used = total = None
    return dict(device=device, util=util, used=used, total=total, temp=temp, watts=watts)
