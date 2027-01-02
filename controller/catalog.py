"""Public project metadata. JSON selects bundled projects and never names executable code."""

import json

from tools.operations import need

from .core.catalog import ROOT

CHALLENGE_FIVE = ("challenge-5", "challenge-5-calibration")
PIPELINES = ("challenge-6", "challenge-6.1")
COMPOSITIONS = ("challenge-8", "challenge-8.1")
FULL_COLLECTIONS = ("challenge-5", *PIPELINES, "challenge-7", *COMPOSITIONS)
STRESS = "challenge-9-pilot"
REVISION = "challenge-9-pilot-r2"
CLARIFIED = "challenge-9-pilot-r2.1"
REVISIONS = (REVISION, CLARIFIED)
STRESS_PILOTS = (STRESS, *REVISIONS)
COLLECTION = (*CHALLENGE_FIVE, *PIPELINES, "challenge-7", "challenge-8-pilot", *COMPOSITIONS, *STRESS_PILOTS)
PILOT_SIZES = {"challenge-5-pilot": 8, "challenge-8-pilot": 8, **dict.fromkeys(STRESS_PILOTS, 16)}


def recovery_seconds(profile):
    return 300 if profile in STRESS_PILOTS else 360


TWO_ROUND = ("challenge-4", "challenge-5-pilot", *COLLECTION)
LEVELS = ("intermediate", "advanced", "expert", "challenge")


def check_contract(row, slug, task=None):
    """Versioned project metadata describes the trusted builder. It cannot change worker dispatch."""
    spec = row.get("contract")
    runtime = {"python": "python311", "vision": "python311-opencv",
               "cpp": "cpp20", "graphics": "cpp20"}[slug]
    need(isinstance(spec, dict) and set(spec) == {
        "version", "family", "task_type", "skills", "runtime", "data_format", "grader"
    } and type(spec["version"]) is int and spec["version"] == 1
        and isinstance(spec["family"], str) and spec["family"].strip()
        and spec["task_type"] in ("repair", "implementation", "refactor")
        and isinstance(spec["skills"], list) and spec["skills"]
        and all(isinstance(s, str) and s.strip() for s in spec["skills"])
        and len(set(spec["skills"])) == len(spec["skills"])
        and spec["runtime"] == runtime
        and spec["data_format"] == ("json-rows" if row["language"] == "py" else "length-prefixed-rows")
        and spec["grader"] in ("absolute-1e-6", "exact-integer"), "Invalid project contract for " + row["id"])
    if task:
        need(spec["grader"] == ("absolute-1e-6" if task.floating else "exact-integer")
             and (runtime == "cpp20") == (task.lang == "cpp"), "Worker contract mismatch for " + task.id)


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
            for field, allowed in (("profiles", (*profiles, *TWO_ROUND)), ("smoke_profiles", row["profiles"])):
                values = row[field]
                need(isinstance(values, list) and len(values) == len(set(values))
                     and set(values) <= set(allowed), f"Invalid {field} for {key}")
            current = set(TWO_ROUND).intersection(row["profiles"])
            legacy = "complete" in row["profiles"]
            need((legacy and current <= {"challenge-4"} and len(set(row["profiles"]) - current) >= 2)
                 or (len(row["profiles"]) == 1 and current) or set(row["profiles"]) in (set(CHALLENGE_FIVE), set(PIPELINES), set(COMPOSITIONS), set(REVISIONS)),
                 f"Missing profile for {key}")
            versions = ["3", "4"] if "preview" in row["profiles"] else ["4"] if legacy else []
            if current:
                versions.append("5")
            need(row["framework_versions"] == versions, f"Invalid framework versions for {key}")
            if current - {"challenge-4"}:
                check_contract(row, slug)
            if legacy or current.intersection(profiles):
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
        if profile in TWO_ROUND and profile != "challenge-4":
            check_contract(row, row["domain"], t)
        need((t.title, t.lang, t.domain, t.difficulty.lower()) ==
             (row["title"], row["language"], domains[row["domain"]].title, row["difficulty"]),
             "Catalog differs from implementation for " + t.id)
