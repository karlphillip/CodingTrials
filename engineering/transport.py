"""One OpenAI-compatible response per call, optional loopback via Windows Node."""

import json
import os
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

from bench import endpoint
from bench.grader import InfrastructureError


def check_url(url, windows):
    parts = urlsplit(url)
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or parts.path != "/v1"
        or parts.username is not None
        or parts.query
        or parts.fragment
    ):
        raise ValueError("Specify an HTTP(S) base URL ending in /v1 without credentials or query")
    if windows and (not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/v1", url) or not parts.port):
        raise ValueError("Windows interop requires http://127.0.0.1:PORT/v1")
    return parts


def request(url, windows, path, timeout, body=None):
    parts = check_url(url, windows)
    if not windows:
        return endpoint.call(url, path, timeout, body)
    spec = dict(
        port=parts.port, path=path, timeout=timeout, body=body, key=os.getenv("LEB_API_KEY")
    )
    js = Path(__file__).with_name("loopback.js").read_text()
    try:
        p = subprocess.run(
            ["node.exe", "-e", js],
            input=json.dumps(spec).encode(),
            capture_output=True,
            timeout=timeout + 8,
        )
        if p.returncode == 124:
            raise endpoint.Deadline()
        if p.returncode:
            raise InfrastructureError(f"Windows loopback error {p.returncode}: {p.stderr[:180]!r}")
        return json.loads(p.stdout)
    except subprocess.TimeoutExpired as e:
        raise endpoint.Deadline() from e
    except endpoint.Deadline:
        raise
    except (OSError, ValueError) as e:
        raise InfrastructureError(
            "Windows node.exe interop failed. Check node.exe and the current Strata port."
        ) from e


def sample(manifest, messages):
    p = manifest["protocol"]
    req = dict(
        model=manifest["model"],
        messages=messages,
        temperature=p["temperature"],
        max_tokens=p["max_tokens"],
        stream=False,
    )
    start = time.monotonic()
    try:
        result = request(
            manifest["base_url"], p["windows"], "chat/completions", p["timeout_s"], req
        )
    except endpoint.Deadline:
        return dict(
            content="",
            failure="generation_timeout",
            generation_s=round(time.monotonic() - start, 6),
        )
    elapsed = round(time.monotonic() - start, 6)
    try:
        item = result["choices"][0]
        msg = item["message"]["content"]
        stop = item.get("finish_reason")
        if msg is None and stop == "length":
            msg = ""
        if not isinstance(msg, str) or stop not in (None, "stop", "length"):
            raise ValueError("unexpected completion")
        msg.encode("utf8")
        served = result.get("model")
        if served and served != manifest["model"]:
            raise InfrastructureError(f"Endpoint returned a different model ID: {served!r}")
        usage = result.get("usage") or {}
        counts = {
            k: usage[k]
            for k in ("prompt_tokens", "completion_tokens")
            if type(usage.get(k)) == int and usage[k] >= 0
        }
        return dict(
            content=msg,
            failure="truncated" if stop == "length" else None,
            finish_reason=stop,
            served_model=served,
            generation_s=elapsed,
            **counts,
        )
    except (KeyError, IndexError, TypeError, AttributeError, ValueError) as e:
        raise InfrastructureError("Invalid completion payload, no score recorded") from e
