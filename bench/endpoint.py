"""Small nonstreaming client for a local OpenAI-compatible chat endpoint."""
import json
import os
import signal
import time
from urllib import request, error, parse
from .grader import InfrastructureError, extract_code, judge, evaluate
from .score import write_json
from .tasks import fingerprint


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


class Deadline(TimeoutError):
    pass


def call(base,path,timeout,body=None):
    parsed = parse.urlsplit(base)
    if (parsed.scheme not in ("http","https") or not parsed.hostname or parsed.username is not None
            or parsed.query or parsed.fragment):
        raise ValueError("Provide a trusted HTTP(S) base URL without credentials or query, ending in /v1.")
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type":"application/json"}
    if os.getenv("LEB_API_KEY"):
        headers["Authorization"] = "Bearer "+os.environ["LEB_API_KEY"]
    req = request.Request(base.rstrip("/")+"/"+path, data=data, headers=headers)
    opener = request.build_opener(NoRedirect(), request.ProxyHandler({}))
    def stop(*_):
        raise Deadline("generation deadline exceeded")
    prior = signal.signal(signal.SIGALRM,stop)
    signal.setitimer(signal.ITIMER_REAL,timeout)
    try:
        with opener.open(req,timeout=timeout) as response:
            raw = response.read(4*1024*1024+1)
            if len(raw)>4*1024*1024:
                raise InfrastructureError("Endpoint response exceeds 4 MiB")
            return json.loads(raw)
    except error.HTTPError as e:
        raise InfrastructureError(f"HTTP {e.code} from model service. Verify model ID, API and context.") from e
    except error.URLError as e:
        if isinstance(e.reason,TimeoutError):
            raise Deadline from e
        raise InfrastructureError(f"Cannot reach the model service. {e.reason}") from e
    except TimeoutError as e:
        raise Deadline from e
    except (OSError,ValueError) as e:
        raise InfrastructureError("Invalid response or connection lost") from e
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,prior)


def sample(manifest,messages):
    p = manifest["protocol"]
    req = dict(model=manifest["model"],messages=messages,temperature=p["temperature"],
               max_tokens=p["max_tokens"],stream=False)
    start = time.monotonic()
    try:
        reply = call(manifest["base_url"],"chat/completions",p["timeout_s"],req)
    except Deadline:
        return dict(content="",failure="generation_timeout",generation_s=round(time.monotonic()-start,4))
    seconds = round(time.monotonic()-start,4)
    try:
        item = reply["choices"][0]
        msg = item["message"]["content"]
        if msg is None:
            msg = ""
        if not isinstance(msg,str):
            raise TypeError
        finish = item.get("finish_reason")
        usage = reply.get("usage") or {}
        counts = {k:usage[k] for k in ("prompt_tokens","completion_tokens") if type(usage.get(k))==int}
        return dict(content=msg,finish_reason=finish,served_model=reply.get("model"),
                    failure="truncated" if finish=="length" else None,generation_s=seconds,**counts)
    except (KeyError,IndexError,TypeError,AttributeError) as e:
        raise InfrastructureError("Expected choices[0].message.content in chat response") from e


def revision_prompt(result):
    info = result.get("example_failure",result.get("details",""))
    if result["solved"]:
        info = "Both examples passed. Check edge cases and the contract."
    return (f"Public check: {result['status']}. {info[:1400]}\nReview the original contract and "
            "provide your final complete replacement source. Source only, even when unchanged.")


def trial(t,trial_no,manifest,folder,runner):
    """The revision is committed before either candidate is run on held-out data."""
    row = dict(id=t.id,trial=trial_no)
    messages = [{"role":"user","content":t.prompt()}]
    answers = {}
    stages = manifest["protocol"]["stages"]
    for stage in stages:
        path = folder/"answers"/f"{t.id}-{trial_no}-{stage}.json"
        identity = fingerprint([manifest,t.id,trial_no,stage,messages])
        if path.exists():
            cached = json.loads(path.read_text())
            if cached["identity"]!=identity or fingerprint(cached["reply"])!=cached["digest"]:
                raise InfrastructureError("Cached result or prompt changed. Use a fresh run directory.")
            result = cached["reply"]
        else:
            result = sample(manifest,messages)
            write_json(path,dict(identity=identity,messages=messages,reply=result,digest=fingerprint(result)))
        source = extract_code(result["content"])
        answers[stage] = (result,source)
        if stage=="direct" and "revised" in stages:
            public = (judge(t,dict(status=result["failure"]),True) if result["failure"]
                      else evaluate(t,source,runner,True))
            row["public_feedback"] = revision_prompt(public)
            messages.extend([{"role":"assistant","content":source or "[No complete source returned.]"},
                             {"role":"user","content":row["public_feedback"]}])
    for stage,(reply,source) in answers.items():
        g = (judge(t,dict(status=reply["failure"])) if reply["failure"] else evaluate(t,source,runner))
        g.update({k:v for k,v in reply.items() if k not in ("content","failure")})
        g["source_digest"] = fingerprint(source)
        row[stage] = g
    return row
