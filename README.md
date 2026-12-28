# opencode-free-harness

Free-tier OpenCode models (DeepSeek V4.1 Flash and friends) for **any** OpenAI-compatible
client — no account, no API key — with fallback rotation so you never run dry.

## Quick start

```sh
./install.sh          # installs @opencode/cli, checks python3
python3 shim.py       # starts the local endpoint on 127.0.0.1:8787
```

Point any OpenAI client at `http://127.0.0.1:8787/v1` with any API key value.

With [pi](https://github.com/earendil-works/pi-coding-agent), add to `~/.pi/agent/models.json`:

```json
"opencode-free": {
  "baseUrl": "http://127.0.0.1:8787/v1",
  "apiKey": "shim",
  "api": "openai-completions",
  "models": [
    {"id": "deepseek-v4.1-flash-free", "name": "DeepSeek V4.1 Flash (free)",
     "reasoning": false, "input": ["text"],
     "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
     "contextWindow": 200000, "maxTokens": 32000}
  ]
}
```

```sh
pi --provider opencode-free --model deepseek-v4.1-flash-free
```

## How it works

OpenCode's inference gateway (`opencode.ai/inference`) serves free-tier models to the real
OpenCode client without login. The gateway fingerprints the TLS client, so curl and friends
can't talk to it directly — you have to go through the actual `opencode` binary. The shim
wraps it:

```
any OpenAI client -> shim.py (OpenAI-compatible, 127.0.0.1:8787)
                  -> opencode run --format json --model opencode/<id>
                  -> gateway (free tier, no account)
```

On failure the shim walks a chain: requested model -> each exit-IP hop -> other free models
(`mimo-v2.6-flash-free`, `nemotron-3.5-lightning-free`) -> your local model (optional).
Telemetry is stripped from every invocation.

## Exit-IP rotation (optional)

Set `OPENCODE_FREE_PROXY` to a comma-separated list of HTTP/SOCKS proxies; failed models are
retried through each hop before falling through.

- **Tor** (free, per-circuit IPs): `brew install tor && tor &` then
  `OPENCODE_FREE_PROXY=socks5h://127.0.0.1:9050 python3 shim.py`
- **Second machine**: run `python3 teon-proxy.py 8900` there, tunnel with
  `ssh -f -N -L 8899:127.0.0.1:8900 user@host`, then
  `OPENCODE_FREE_PROXY=http://127.0.0.1:8899 python3 shim.py`

## Notes

- Free model IDs change with the promotion; check `opencode models | grep free`.
- Anonymous requests (no client identity) hit a much stricter quota than the client path.
- Rotation hops are insurance, not a requirement — the client path alone works account-free.
- Free tiers come and go; this is a harness, not an entitlement.

## License

MIT