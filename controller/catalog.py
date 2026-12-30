"""Public project metadata. JSON selects bundled projects and never names executable code."""

import json

from tools.operations import need

from .core.catalog import ROOT

LEVELS = ("intermediate", "advanced", "expert", "challenge")


def read(domains, profiles, root=None):
    records = {}
    seen = set()
    for slug in domains:
        path = (root or ROOT / "domains") / slug / "catalog.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        need(data["schema"] == 1 and data["domain"] == slug and data["projects"],
             f"Invalid catalog header in {path}")
        for row in data["projects"]:
            key = row["id"]
            need(isinstance(key, str) and key and key not in seen, f"Duplicate or invalid project {key}")
            seen.add(key)
            need(all(isinstance(row[k], str) and row[k].strip()
                     for k in ("title", "goal", "expected_result")), f"Missing description for {key}")
            need(row["difficulty"] in LEVELS and row["language"] in ("py", "cpp"),
                 f"Invalid difficulty or language for {key}")
            for field, allowed in (("profiles", (*profiles, "challenge-4")), ("smoke_profiles", row["profiles"])):
                values = row[field]
                need(isinstance(values, list) and len(values) == len(set(values))
                     and set(values) <= set(allowed), f"Invalid {field} for {key}")
            current = "challenge-4" in row["profiles"]
            legacy = "complete" in row["profiles"]
            need((legacy and len(set(row["profiles"]) - {"challenge-4"}) >= 2)
                 or row["profiles"] == ["challenge-4"],
                 f"Missing profile for {key}")
            versions = ["3", "4"] if "preview" in row["profiles"] else ["4"] if legacy else []
            if current:
                versions.append("5")
            need(row["framework_versions"] == versions, f"Invalid framework versions for {key}")
            if legacy or (current and "challenge-4" in profiles):
                records[key] = dict(row, domain=slug)
    return records


def verify(items, records, profile, smoke, domains):
    """Keep authored membership and generator contracts in sync before scheduling."""
    field = "smoke_profiles" if smoke else "profiles"
    expected = {key for key, row in records.items() if profile in row[field]}
    need(len(items) == len(expected) and {t.id for t in items} == expected,
         f"Catalog membership differs for {profile} ({field})")
    for t in items:
        row = records[t.id]
        need((t.title, t.lang, t.domain, t.difficulty.lower()) ==
             (row["title"], row["language"], domains[row["domain"]].title, row["difficulty"]),
             "Catalog differs from implementation for " + t.id)
