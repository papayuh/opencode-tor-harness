# opencode-free-harness

Use OpenCode's free-tier models (DeepSeek V4.1 Flash and friends) from **any** OpenAI-compatible
client — no account, no API key — with automatic rotation so you never run dry.

## How it works

OpenCode's inference gateway (`opencode.ai/inference`) gives free-tier models to the real
OpenCode client without login. The gateway fingerprints the TLS client, so curl/pi can't talk
to it directly — you have to go through the actual `opencode` binary. This repo wraps it:

```
any OpenAI client  ->  shim.py (127.0.0.1:8787, OpenAI-compatible)
                     ->  opencode run --format json --model opencode/<id>
                     ->  gateway (free tier, Bearer "public", no account)
```

When a model fails (quota, network), the shim walks a fallback chain:

```
deepseek-v4.1-flash-free
  -> deepseek-v4.1-flash-free via exit-IP proxy (optional, see below)
  -> mimo-v2.6-flash-free
  -> nemotron-3.5-lightning-free
  -> your local model (optional)
```

Telemetry is stripped from every invocation (`OPENCODE_DISABLE_TELEMETRY`, `DO_NOT_TRACK`,
autoupdate, error reporting, LSP downloads).

## Install

1. `npm install -g @opencode/cli`
2. `python3 shim.py` (add the launchd/systemd unit if you want it persistent)
3. Point your client at `http://127.0.0.1:8787/v1`, any API key.

### pi

Add to `~/.pi/agent/models.json`:

```json
"opencode-free": {
  "baseUrl": "http://127.0.0.1:8787/v1",
  "apiKey": "shim",
  "api": "openai-completions",
  "models": [
    {"id": "deepseek-v4.1-flash-free", "name": "DeepSeek V4.1 Flash (free)",
     "reasoning": false, "input": ["text"], "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
     "contextWindow": 200000, "maxTokens": 32000}
  ]
}
```

Then: `pi --provider opencode-free --model deepseek-v4.1-flash-free`

## Exit-IP rotation (optional)

The free quota is per-IP. If you have a second machine, run `teon-proxy.py` there
(a tiny HTTP CONNECT proxy), tunnel to it, and start the shim with:

```
OPENCODE_FREE_PROXY=http://127.0.0.1:8899 python3 shim.py
# with: ssh -f -N -L 8899:127.0.0.1:8899 user@second-machine
```

Failed free models are retried through the second IP before falling through.

## Notes

- Free model IDs change with the promotion; check `opencode models | grep free`.
- Anonymous (no `Bearer public`) requests hit a much stricter quota than the client path.
- This is a harness, not an endorsement — free tiers come and go.