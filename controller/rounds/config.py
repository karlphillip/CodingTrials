"""Non-secret benchmark inputs. A settings file cannot select a run policy."""
import json
import os

from tools.operations import need

CONNECTION = ("model", "base_url", "transport", "context")
REQUIRED = ("model_version", "effort", "drafting", "loops", "pictures",
            "strata_version", "engine_version")
FIELDS = (*CONNECTION, *REQUIRED, "model_name")


def _unique(pairs):
    values = dict(pairs)
    need(len(pairs) == len(values), "Duplicate field in --config")
    return values


def load(path):
    if not path:
        return {}
    values = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
    need(isinstance(values, dict) and values.keys() <= set(FIELDS),
         "Only connection and model fields are allowed in --config. See docs/TWO-ROUND.md")
    for key, value in values.items():
        if key == "context":
            need(type(value) is int and value > 0, "Use a positive integer context in --config")
        else:
            need(isinstance(value, str) and value.strip() and value.isprintable(),
                 f"Expected nonempty text for {key} in --config")
        if key in ("loops", "pictures"):
            need(value in ("on", "off", "unknown"), f"Invalid {key} in --config")
        if key == "transport":
            need(value in ("auto", "direct", "windows"), "Invalid transport in --config")
    return values


def resolve(args):
    """CLI > explicit settings file > connection environment > defaults."""
    values = load(args.config)
    defaults = {"transport": "auto", "context": 131072 if args.action == "benchmark" or args.config else 0}
    for key in FIELDS if args.action == "benchmark" else CONNECTION:
        if getattr(args, key) is not None:
            continue
        value = values.get(key)
        if value is None and key in CONNECTION:
            value = os.getenv("LEB_" + key.upper()) or defaults.get(key)
        if key == "context":
            value = int(value)
        setattr(args, key, value)
    if args.action == "benchmark":
        missing = ["--" + k.replace("_", "-") for k in REQUIRED if not getattr(args, k)]
        need(not missing, "Supply via --config or flags: " + ", ".join(missing))


def connection(parser, input_path):
    parser.add_argument("--config", type=input_path, help="local JSON settings, overridden by flags")
    parser.add_argument("--model")
    parser.add_argument("--base-url")
    parser.add_argument("--transport")
    parser.add_argument("--context", type=int)
