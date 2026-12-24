"""Track definitions, signatures and fixed, editable paths."""

import difflib
import json
import re
from dataclasses import dataclass, replace
from pathlib import Path

from bench import grader
from bench import tasks as pilot

from . import data

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = ROOT / "projects"
LANG_CPP = {"cp11", "cp12", "cp13", "cp14", "cv12", "cv14", "cg12", "cg14"}
FLOATS = {"cv12", "cg11", "cg12", "cg13", "cg14"}
DOMAIN = dict(py="Python", cp="C++", cv="Vision", cg="Graphics")


def near_clip(triangle, near):
    """Clip an ordered triangle of [x,y,z,u] vertices to z>=near in camera space.
    Traverse the directed edges (2,0),(0,1),(1,2). Emit a linearly interpolated
    intersection only when the endpoints are strictly on opposite sides, then
    emit the end vertex if inside or on-plane. Interpolate all four components.
    Return the flattened sequence, even if it has fewer than three vertices."""
    vertices = [triangle[i : i + 4] for i in range(0, 12, 4)]
    out = []
    for a, b in zip(vertices[-1:] + vertices, vertices):
        if a[2] < near < b[2] or b[2] < near < a[2]:
            t = (near - a[2]) / (b[2] - a[2])
            out.extend(x + t * (y - x) for x, y in zip(a, b))
        if b[2] >= near:
            out.extend(b)
    return out


def load_tree(path):
    return {
        f.relative_to(path).as_posix(): f.read_text(encoding="utf8")
        for f in sorted(path.rglob("*"))
        if f.is_file() and "__pycache__" not in f.parts
    }


def parse_submission(editable, text):
    src = grader.extract_code(text)
    if not src or len(src.encode("utf-8")) > grader.SOURCE_LIMIT:
        return None
    markers = list(re.finditer(r"^@@ ([^\r\n]+)\r?$", src, flags=re.M))
    if not markers:
        return {editable[0]: src + "\n"} if len(editable) == 1 else None
    if markers[0].start() != 0 or sorted(m[1] for m in markers) != editable:
        return None
    out = {}
    for i, m in enumerate(markers):
        end = markers[i + 1].start() if i + 1 < len(markers) else len(src)
        body = src[m.end() : end].strip("\r\n")
        if not body.strip():
            return None
        out[m[1]] = body + "\n"
    return out


@dataclass
class Issue:
    id: str
    title: str
    lang: str
    domain: str
    cases: list
    expected: list
    dev: int
    floating: bool
    base: dict
    correct: dict
    statement: str
    task: object = None

    @property
    def editable(self):
        return sorted(self.correct)

    @property
    def modes(self):
        return ["release", "checked"] if self.lang == "cpp" else ["release"]

    def prompt(self):
        if self.task:
            return self.statement
        limits = (
            "All output values must be finite. Absolute tolerance 1e-6 for real-valued outputs."
            if self.floating
            else "All outputs must match integers exactly."
        )
        form = (
            "Return the complete replacement source of " + self.editable[0] + " only."
            if len(self.editable) == 1
            else "Return all editable files in one reply. Start each with a separate line @@ path, exactly as shown. "
            "Return complete replacement files, including unchanged editable files."
        )
        env = (
            "C++20 and the standard library only. Both release and ASan/UBSan builds must pass."
            if self.lang == "cpp"
            else "Python 3.11. Use the standard library"
            + (" plus NumPy and OpenCV (cv2)." if self.id == "cv11" else " only.")
        )
        context = "\n\n".join(
            "@@ " + key + "\n" + self.base[key].rstrip()
            for key in [*sorted(set(self.base) - set(self.editable)), *self.editable]
        )
        examples = "\n".join(
            f"solve({', '.join(map(str, c))}) -> {a}"
            for c, a in zip(self.cases[:2], self.expected[:2])
        )
        return (
            f"{self.statement}\n{env} {limits}\n"
            "Only the listed editable files may change. Preserve the API. No I/O, tests, external processes "
            "or additional dependencies. Independent solve calls run in a common process.\n"
            f"Editable: {', '.join(self.editable)}. {form} No prose or fences.\n\n"
            f"Consumer examples (required behavior)\n{examples}\n\nProject files\n{context}"
        )

    def parse(self, text):
        return parse_submission(self.editable, text)

    def change(self, after):
        if not after:
            return ""
        return "".join(
            "".join(
                difflib.unified_diff(
                    self.base.get(p, "").splitlines(True),
                    after[p].splitlines(True),
                    fromfile="a/" + p,
                    tofile="b/" + p,
                )
            )
            for p in self.editable
        )

    def packet(self, files, indices, mode):
        if sorted(files) != self.editable or mode not in self.modes:
            raise ValueError("Unexpected submission paths or build mode")
        rows = [self.cases[i] for i in indices]
        if self.task:
            p = grader.packet(replace(self.task, cases=rows), files[self.editable[0]])
            tree = {self.editable[0]: p["program"]}
            stdin = p["stdin"]
        else:
            tree = self.base | files
            if self.lang == "py":
                stdin = "".join(json.dumps(a, allow_nan=False) + "\n" for a in rows)
            else:
                stdin = "".join(" ".join(map(str, [len(v), *v])) + "\n" for (v,) in rows)
        return dict(files=tree, stdin=stdin, lang=self.lang, mode=mode)


def project(key, seed):
    root = PROJECTS / key
    body = (root / "issue.md").read_text(encoding="utf-8").strip()
    base = load_tree(root / "base")
    ref = load_tree(root / "reference")
    lang = "cpp" if key in LANG_CPP else "py"
    if lang == "cpp":
        for name in ["CMakeLists.txt", "main.cpp", "types.hpp"]:
            base["include/types.hpp" if name == "types.hpp" else name] = (
                PROJECTS / "shared" / name
            ).read_text()
    else:
        base["main.py"] = (PROJECTS / "shared/main.py").read_text()
    if not ref or not ref.keys() <= base.keys():
        raise ValueError(key)
    cases, answers = data.materialize(key, seed)
    return Issue(
        key,
        body.splitlines()[0][2:],
        lang,
        DOMAIN[key[:2]],
        cases,
        answers,
        4,
        key in FLOATS,
        base,
        ref,
        body,
    )


def functions(seed):
    extra = json.loads((ROOT / "engineering/regressions.json").read_text())
    for t, u in zip(pilot.suite(seed), pilot.suite(seed + 982451653)):
        if t.id == "cg02":
            t = replace(t, oracle=near_clip, mutant=("if b[2] >= near:", "if b[2] > near:"))
        items = [x for x in extra if x["id"] == t.id]
        cases = t.cases[:4] + [tuple(x["arguments"]) for x in items] + t.cases[4:] + u.cases[4:]
        expected = [t.oracle(*c) for c in cases]
        for j, item in enumerate(items):
            if expected[j + 4] != item["expected"]:
                raise ValueError("Regression target drift: " + item["case"])
        name = "main." + t.lang
        text = t.prompt()
        if t.id == "cv03":
            text += "\nUse binary64 division for IoU, then compare the quotient strictly to the threshold."
        if t.id == "py06":
            text += "\nThe half-open output range is enforced independently of the tolerance."
        if t.id == "cg01":
            text += "\nInput normal components can span magnitudes from 1e-200 to 1e200."
        if t.id == "cg02":
            text += "\nValid depths include tiny finite values around 1e-180."
        if t.cpp:
            text += "\nBoth release and checked C++20 builds must pass (libstdc++ assertions, ASan and UBSan)."
        yield Issue(
            t.id,
            t.title,
            t.lang,
            t.domain,
            cases,
            expected,
            4 + len(items),
            t.floating,
            {name: t.wrong_solution() + "\n"},
            {name: t.reference().strip() + "\n"},
            text,
            t,
        )


def suite(track, seed):
    if track == "functions":
        return list(functions(seed))
    if track != "projects":
        raise ValueError("Invalid track")
    return [project(k, seed) for k in sorted(data.SPECS)]
