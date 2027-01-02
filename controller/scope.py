"""Domain selection is independent of implementation language and precedes scheduling."""

from dataclasses import dataclass

from tools.operations import need

from .core.catalog import suite
from . import advanced, catalog, challenge, composition, collection_tasks, expanded, frontier, interactions, pilot, pipelines, revision, stress, systems


@dataclass(frozen=True)
class Domain:
    title: str
    code: str
    slots: int


DOMAINS = {
    "python": Domain("Python", "PY", 32),
    "cpp": Domain("C++", "CP", 32),
    "vision": Domain("Vision", "CV", 32),
    "graphics": Domain("Graphics", "CG", 32),
    "optimization": Domain("Optimization", "PF", 24),
    "repository": Domain("Repository repair", "RP", 24),
    "scientific": Domain("Scientific implementation", "SC", 16),
    "autonomous": Domain("Autonomous engineering", "AG", 16),
}
CORE = ("python", "cpp", "vision", "graphics")
ALIASES = {"all": "all", "computer vision": "vision", "3d graphics": "graphics",
           "3d computer graphics": "graphics", "performance": "optimization"}
for slug, entry in DOMAINS.items():
    for alias in (slug, entry.title.lower(), entry.code.lower()):
        ALIASES[alias] = slug


def canonical(value):
    key = " ".join(value.strip().lower().replace("-", " ").replace("_", " ").split())
    need(key in ALIASES, f"Unknown domain {value!r}. Choose all or " + ", ".join(DOMAINS))
    return ALIASES[key]


def choose(domain, available):
    if domain == "all":
        return tuple(available)
    need(domain in available, f"Domain {domain!r} is unavailable here. Choose all or "
         + ", ".join(available))
    return (domain,)


CHALLENGES = {"challenge": challenge, "challenge-2": expanded, "challenge-3": advanced}
RUNNABLE = ("preview", *CHALLENGES, "complete")
# Keep the original complete selection and legacy runner frozen.
CHALLENGES[frontier.PACK] = frontier
CHALLENGES[pilot.PACK] = pilot
CHALLENGES[collection_tasks.PACK] = collection_tasks
CHALLENGES[collection_tasks.Calibration.PACK] = collection_tasks.Calibration
CHALLENGES[pipelines.PACK] = pipelines
CHALLENGES[pipelines.Revised.PACK] = pipelines.Revised
CHALLENGES[systems.PACK] = systems
CHALLENGES[interactions.PACK] = interactions
CHALLENGES[composition.PACK] = composition
CHALLENGES[composition.Revised.PACK] = composition.Revised
CHALLENGES[stress.PACK] = stress
CHALLENGES[revision.PACK] = revision
CHALLENGES[revision.Clarified.PACK] = revision.Clarified
PACKS = (*RUNNABLE, *catalog.TWO_ROUND)
# Challenge 3 includes Challenge 2. Challenge 1 also has four older C++ projects.
COMPONENTS = ("preview", "challenge", "challenge-3")


def metadata(profile=None):
    return catalog.read(CORE, (*RUNNABLE, profile) if profile in catalog.TWO_ROUND else RUNNABLE)


def projects(domain, smoke=False, profile="preview", difficulty=None):
    need(profile in PACKS, "This profile is a design inventory only")
    need(difficulty is None or difficulty in catalog.LEVELS, "Invalid difficulty")
    available = challenge.DOMAINS if profile == "challenge" else CORE
    titles = {DOMAINS[key].title for key in choose(domain, available)}
    records = metadata(profile)
    if profile == "complete":
        # Catalog order is stable. Shared tasks must agree even on hidden cases.
        unique = {}
        for name in COMPONENTS:
            batch = suite() if name == "preview" else CHALLENGES[name].suite()
            catalog.verify(batch, records, name, False, DOMAINS)
            for task in batch:
                need(unique.setdefault(task.id, task) == task, "Conflicting definitions for " + task.id)
        need(unique.keys() == records.keys(), "Incomplete project catalog")
        items = [unique[key] for key, row in records.items()
                 if not smoke or difficulty or profile in row["smoke_profiles"]]
    else:
        build = CHALLENGES[profile].suite if profile in CHALLENGES else suite
        items = build(smoke and not difficulty)
    catalog.verify(items, records, profile, smoke and not difficulty, DOMAINS)
    items = [t for t in items if t.domain in titles
             and (not difficulty or records[t.id]["difficulty"] == difficulty)]
    need(items and {t.domain for t in items} == titles, "No matching projects for this domain and difficulty")
    if smoke and difficulty:
        # The default smoke set might contain no examples of this level.
        first = {}
        for task in items:
            first.setdefault(task.domain, task)
        return list(first.values())
    return items


def title(domain, profile="preview"):
    if domain == "all" and profile == "challenge":
        return "C++ and Graphics"
    return "All domains" if domain == "all" else DOMAINS[domain].title + " only"


# Public slot identifiers from revision 1 of the v4 design. No model can run a brief.
QUICK = (1, 6, 11, 16)
STANDARD = (1, 3, 6, 8, 9, 11, 14, 16, 17, 19, 22, 24, 25, 27, 30, 32)
PROFILES = {"pilot": 1, "quick": 1, "standard": 3, "research": 3}


def inventory(domain, profile, smoke=False, confirmation=False, difficulty=None):
    """Provide an offline preview even on a machine without a worker or server."""
    need(not confirmation or (profile in CHALLENGES and profile in RUNNABLE and not smoke),
         "Confirmation requires a non-smoke Challenge run")
    if profile in PACKS:
        records = metadata(profile)
        rows = [dict(records[t.id], domain=t.domain, difficulty=t.difficulty)
                for t in projects(domain, smoke, profile, difficulty)]
        repeats = 1 if smoke or profile in catalog.TWO_ROUND else 5 if confirmation else 3
    else:
        need(difficulty is None, "Design slots have no difficulty")
        need(not smoke, "--smoke requires the runnable preview pack")
        repeats = PROFILES[profile]
        rows = []
        for key in choose(domain, CORE if profile in ("quick", "standard") else DOMAINS):
            item = DOMAINS[key]
            if profile == "pilot":
                first = 2 * list(DOMAINS).index(key) + 1
                ids = [f"P{first:02}", f"P{first + 1:02}"]
            else:
                numbers = {"quick": QUICK, "standard": STANDARD}.get(profile, range(1, item.slots + 1))
                ids = [f"{item.code}-{i:03}" for i in numbers]
            rows.extend(dict(id=task_id, domain=item.title) for task_id in ids)
    return dict(domain=domain, difficulty=difficulty, profile=profile, runnable=profile in PACKS, smoke=smoke,
                projects=len(rows), repeats=repeats, trials=len(rows) * repeats, tasks=rows)
