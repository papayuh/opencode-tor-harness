#!/usr/bin/env python3
"""opencode-free shim: OpenAI-compatible endpoint -> real opencode CLI (free tier, no account).

pi (or any OpenAI client) talks to http://127.0.0.1:8787/v1 ; this translates to
`opencode run --format json --model opencode/<id>`. On failure it walks a fallback
chain of other free models before giving up (HTTP 500) so pi's allowedFallbackModels
can take over.

Telemetry is stripped from every opencode invocation (OPENCODE_DISABLE_TELEMETRY,
DO_NOT_TRACK, OPENCODE_DISABLE_AUTOUPDATE, OPENCODE_DISABLE_ERROR_REPORTING).
"""
import json
import os
import subprocess
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8787
PRIMARY = "deepseek-v4.1-flash-free"
LOCAL_URL = "http://127.0.0.1:8080/v1/chat/completions"
LOCAL_MODEL = "qwen4-unbound"
# Optional exit-IP rotation hops: comma-separated list of HTTP/SOCKS proxies
# (e.g. "http://127.0.0.1:8899,socks5h://127.0.0.1:9050"). Failed free models
# are retried through each hop before falling through.
HOPS = [h for h in os.environ.get("OPENCODE_FREE_PROXY", "").split(",") if h.strip()]
FALLBACKS = ["mimo-v2.6-flash-free", "nemotron-3.5-lightning-free"]
ENV = {
    **os.environ,
    "OPENCODE_DISABLE_TELEMETRY": "1",
    "OPENCODE_TELEMETRY_DISABLED": "1",
    "DO_NOT_TRACK": "1",
    "DISABLE_TELEMETRY": "1",
    "DISABLE_ERROR_REPORTING": "1",
    "OPENCODE_DISABLE_AUTOUPDATE": "1",
    "OPENCODE_DISABLE_LSP_DOWNLOAD": "1",
    "SENTRY_DSN": "",
}


def flatten_prompt(messages):
    parts = []
    for m in messages:
        role = m.get("role", "user")
        content = m.get("content", "")
        if isinstance(content, list):  # multi-part
            content = " ".join(
                c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"
            )
        if role == "system":
            parts.append(f"[system]\n{content}")
        else:
            parts.append(f"[{role}]\n{content}")
    return "\n\n".join(parts)


def run_opencode(model_id, prompt, timeout=300, proxy=None):
    cmd = ["opencode", "run", "--format", "json", "--model", f"opencode/{model_id}", prompt]
    env = dict(ENV)
    if proxy:
        env["HTTPS_PROXY"] = proxy
        env["HTTP_PROXY"] = proxy
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, cwd="/tmp")
    texts, usage = [], {"input": 0, "output": 0}
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "text":
            texts.append(ev.get("part", {}).get("text", ""))
        elif ev.get("type") == "step_finish":
            tok = ev.get("part", {}).get("tokens") or {}
            usage["input"] += tok.get("input", 0) or 0
            usage["output"] += tok.get("output", 0) or 0
    return proc.returncode, "".join(texts), usage


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/v1/models"):
            self._send(200, {"data": [{"id": m, "object": "model"} for m in [PRIMARY] + FALLBACKS]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self.path.startswith("/v1/chat/completions"):
            self._send(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._send(400, {"error": "bad json"})
            return
        model = (req.get("model") or PRIMARY).split("/")[-1]
        prompt = flatten_prompt(req.get("messages", []))
        if model == "pi-fallback-test":
            model = "__force_local__"
        chain = [model] + [f for f in FALLBACKS if f != model]
        last_err = None
        text = usage = None
        attempts = []
        for cand in chain:
            if cand == "__force_local__":
                break
            attempts.append((cand, None))
            for hop in HOPS:
                attempts.append((cand, hop))
        for cand, proxy in attempts:
            try:
                rc, t, u = run_opencode(cand, prompt, proxy=proxy)
                if rc == 0 and t.strip():
                    text, usage = t, u
                    break
                last_err = f"rc={rc} empty={not t.strip()}"
            except subprocess.TimeoutExpired:
                last_err = "timeout"
            except Exception as e:  # noqa: BLE001
                last_err = str(e)
        if text is None:
            # free tier exhausted -> rotate to local model
            try:
                body = json.dumps({**req, "model": LOCAL_MODEL, "stream": False}).encode()
                import urllib.request
                r = urllib.request.Request(LOCAL_URL, data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(r, timeout=600) as resp:
                    local = json.loads(resp.read())
                text = local["choices"][0]["message"]["content"]
                lu = local.get("usage", {})
                usage = {"input": lu.get("prompt_tokens", 0), "output": lu.get("completion_tokens", 0)}
            except Exception as e:  # noqa: BLE001
                self._send(500, {"error": {"message": f"free models failed ({last_err}) and local fallback failed: {e}", "type": "server_error"}})
                return
        cid = "chatcmpl-" + uuid.uuid4().hex[:12]
        created = int(time.time())
        if req.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            chunk = {"id": cid, "object": "chat.completion.chunk", "created": created,
                     "model": model, "choices": [{"index": 0, "delta": {"content": text}, "finish_reason": None}]}
            self.wfile.write(b"data: " + json.dumps(chunk).encode() + b"\n\n")
            done = {"id": cid, "object": "chat.completion.chunk", "created": created,
                    "model": model, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
            self.wfile.write(b"data: " + json.dumps(done).encode() + b"\n\ndata: [DONE]\n\n")
        else:
            self._send(200, {"id": cid, "object": "chat.completion", "created": created, "model": model,
                             "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                          "finish_reason": "stop"}],
                             "usage": {"prompt_tokens": usage["input"], "completion_tokens": usage["output"],
                                       "total_tokens": usage["input"] + usage["output"]}})


if __name__ == "__main__":
    print(f"opencode-free shim listening on 127.0.0.1:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()