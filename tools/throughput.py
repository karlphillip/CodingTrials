"""Request-level measurements shared by the CSV writer and both offline reports."""
from dataclasses import dataclass
import math

from .report_parts import DOMAINS


@dataclass(frozen=True)
class Request:
    project: str
    retry: int  # zero identifies the budgeted request
    status: str
    seconds: float
    prompt: int | None
    tokens: int | None
    offered: int | None
    accepted: int | None

    @property
    def domain(self):
        return DOMAINS[self.project[:2]]

    @property
    def label(self):
        return self.project + (f" · retry {self.retry}" if self.retry else "")

    @property
    def rate(self):
        if self.tokens is not None and self.seconds > 0:
            return self.tokens / self.seconds

    @property
    def acceptance(self):
        if self.offered:
            return 100 * self.accepted / self.offered

    def portable(self):
        """Explicit allowlist. Never serialize a provider object or a model response."""
        return dict(round=2 if self.retry else 1, status=self.status, generation_s=self.seconds,
                    prompt_tokens=self.prompt, completion_tokens=self.tokens,
                    draft=None if self.offered is None else dict(offered=self.offered, accepted=self.accepted))


def requests(rows):
    """Controller checkpoints use numeric string keys that can be stored in lexical order."""
    result = []
    for row in rows:
        calls = row.get("requests", {})
        for i in range(len(calls)):
            c = calls[str(i + 1)]
            d = c.get("draft") or {}
            result.append(Request(row["id"], i, c["status"], c["generation_s"], c.get("prompt_tokens"),
                                  c.get("completion_tokens"), d.get("offered"), d.get("accepted")))
    return result


@dataclass(frozen=True)
class Summary:
    count: int
    measured: int
    tokens: int
    seconds: float
    drafts: int
    offered: int
    accepted: int

    @property
    def rate(self):
        return self.tokens / self.seconds if self.seconds else None

    @property
    def acceptance(self):
        return 100 * self.accepted / self.offered if self.offered else None

    @property
    def display(self):
        if not self.measured:
            return "—"
        return f"{self.rate:.1f}" + ("*" if self.measured != self.count else "")

    def columns(self):
        """Flat CSV totals describe complete rounds only. Partial data stays in requests_json."""
        full = self.count and self.measured == self.count
        drafts = self.count and self.drafts == self.count
        return [self.tokens if full else None, round(self.rate, 6) if full else None,
                self.offered if drafts else None, self.accepted if drafts else None]


def summarize(calls):
    calls = list(calls)
    # Pair numerator and denominator. An unmetered timeout contributes to run time only.
    valid = [c for c in calls if c.rate is not None]
    drafts = [c for c in calls if c.offered is not None]
    return Summary(len(calls), len(valid), sum(c.tokens for c in valid), math.fsum(c.seconds for c in valid),
                   len(drafts), sum(c.offered for c in drafts), sum(c.accepted for c in drafts))


def rounds(calls):
    return (summarize(c for c in calls if not c.retry), summarize(c for c in calls if c.retry))
