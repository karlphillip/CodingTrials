"""Independent, reproducible stress and small development inputs."""

from bench.tasks import fingerprint
from controller.systems import Workload


class Burst(Workload):
    def inputs(self, key):
        # Show isolated masks. Reserve combinations and larger data for withheld cases.
        for i, size in enumerate(
            (
                4,
                8,
                12,
                16,
                0,
                18,
                22,
                23,
                27,
                35,
                38,
                42,
                48,
                52,
                60,
                68,
                70,
                72,
                0,
                76,
                80,
                83,
                87,
                90,
                95,
                98,
                99,
                100,
            )
        ):
            seed = int(fingerprint(["load-v1", key, i])[:7], 16)
            flags = (0, 1, 2, 4)[i] if i < 4 else (i - 4) % 8
            yield ([seed, max(1, size * self.scale // 100) if size else 0, flags],)

    def build(self, key, expected):
        item = super().build(key, expected)
        item.statement = item.statement.replace(
            "The three policies combine independently.",
            "All mask numbers are literal values.\n"
            "A mask M is active when (flags & M) == M. For example flags=5\n"
            "activates masks 1, 4 and 5 but neither 3 nor 6. Apply all active rules.",
        )
        return item


def faults(*paths):
    """One real combined-policy omission per negative control."""
    return tuple(
        (p, f"(flags & {m}) == {m}", "0") for p, m in zip(paths, (3, 5, 6), strict=True)
    )
