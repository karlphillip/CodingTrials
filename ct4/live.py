"""Optional Textual viewer. No controller process management or result writes."""

import asyncio
from datetime import timedelta

from textual import work
from textual.app import App, ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Footer, ProgressBar, Static

from . import monitor, resources


def metric(value, unit):
    return "n/a" if value is None else f"{value:.1f}{unit}"


def resource_text(host, gpu, selection):
    system, cpu, used, total = host
    ram = f"{used / 2**30:.1f} / {total / 2**30:.1f} GiB" if total else "n/a"
    line = f"{system}    CPU {metric(cpu, '%')}    RAM {ram}"
    if gpu is None:
        return line + ("\nGPU disabled" if selection == "off" else "\nGPU unavailable")
    vram = f"{gpu['used']:.0f} / {gpu['total']:.0f} MiB" if gpu["used"] is not None else "n/a"
    return (line + f"\nGPU {gpu['device']}   {metric(gpu['util'], '%')}    VRAM {vram}"
            f"    {metric(gpu['temp'], ' °C')}    {metric(gpu['watts'], ' W')}")


class LiveDashboard(App):
    TITLE = "CodingTrials"
    BINDINGS = [("r", "refresh_data", "Refresh"), ("q", "quit", "Close viewer")]
    CSS = """
    Screen { background: #101926; color: #e6edf6; }
    VerticalScroll { padding: 0 2; }
    #heading { color: #64e6c6; text-style: bold; margin-top: 1; }
    #state { margin-top: 1; text-style: bold; }
    ProgressBar { width: 100%; }
    ProgressBar Bar { width: 1fr; }
    #results, #devices { background: #1b2b40; padding: 0 1; margin-top: 1; }
    #calls { padding: 0 1; color: #8ed8ff; background: #1b2b40; }
    #checkpoint { color: #b7c8df; }
    #warning { color: #ffba89; }
    """

    def __init__(self, folder):
        super().__init__()
        self.folder = folder
        self.verified_result = None
        self.busy = False

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static("CodingTrials   /   Reading checkpoint…", id="heading", markup=False)
            yield Static(id="state", markup=False)
            yield ProgressBar(show_eta=False)
            for name in ("checkpoint", "results", "calls", "devices", "warning"):
                yield Static(id=name, markup=False)
        yield Footer()

    def on_mount(self):
        self.set_interval(5, self.tick)
        self.action_refresh_data()

    def action_refresh_data(self):
        self.verified_result = None
        self.tick()

    def tick(self):
        if not self.busy:
            self.busy = True
            self.poll()

    @work
    async def poll(self):
        # Keep key handling responsive even during validation or a slow device query.
        try:
            data = self.verified_result
            if data is None:
                data = await asyncio.to_thread(monitor.snapshot, self.folder, details=True)
                if data["verified"]:
                    self.verified_result = data
            self.display_progress(data)
            host, gpu = await asyncio.gather(asyncio.to_thread(resources.host),
                                             asyncio.to_thread(resources.gpu, data["gpu"]))
            self.show_text("devices", resource_text(host, gpu, data["gpu"]))
        except (OSError, KeyError, ValueError, TypeError, RuntimeError) as exc:
            self.show_text("warning", f"Checkpoint unavailable ({type(exc).__name__}). Retrying in 5 s.")
            self.show_text("heading", "CodingTrials")
            self.show_text("state", "Waiting for a valid checkpoint")
            self.query_one(ProgressBar).update(total=None)
            for name in ("checkpoint", "results", "calls", "devices"):
                self.show_text(name, "")
        finally:
            self.busy = False

    def show_text(self, name, value):
        self.query_one("#" + name, Static).update(value)

    def display_progress(self, data):
        self.show_text("heading", f"CodingTrials   /   {data['label']}   /   {data['pack']}\n"
                       f"{data['model']}   ·   Difficulty {data['difficulty']}")
        eta = data["estimated_remaining_s"]
        remaining = str(timedelta(seconds=eta)) if eta is not None else "—"
        self.show_text("state", f"{data['state'].upper()}    {data['saved']} / {data['total']} saved"
                       f"    Session {data['session'] or '—'}    ETA {remaining}")
        self.query_one(ProgressBar).update(total=data["total"], progress=data["saved"])
        task = data["next_unsaved"]
        next_task = f"    Next unsaved {task[0]} · repeat {task[1]}" if task else ""
        self.show_text("checkpoint", f"Last update {data['last_update_utc'] or '—'}{next_task}")
        rows = [f"{'Domain':<14}{'Saved':>10}{'Direct':>11}{'Assisted':>12}"]
        for name, group in data["domains"].items():
            count = group["saved"]
            saved = f"{count}/{group['total']}"
            direct, assisted = (f"{group[key]}/{count}" if count else "—" for key in ("direct", "assisted"))
            rows.append(f"{name:<14}{saved:>10}{direct:>11}{assisted:>12}")
        self.show_text("results", "\n".join(rows))
        rate = metric(data["tokens_per_s"], " completion tok/s")
        self.show_text("calls", f"{data['requests']} requests    {data['repairs']} repairs    {rate}")
        self.show_text("warning", "Verified final results" if data["verified"] else
                       "Provisional counts from saved trials only")
