#!/bin/sh
# opencode-free-harness installer — minimal setup, no account needed.
set -e

command -v node >/dev/null 2>&1 || { echo "node missing — install Node 18+ first"; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 missing"; exit 1; }

if ! command -v opencode >/dev/null 2>&1; then
  echo "installing @opencode/cli ..."
  npm install -g @opencode/cli
fi

echo
echo "Ready. Start the shim:"
echo "  python3 shim.py"
echo
echo "Then point any OpenAI-compatible client at http://127.0.0.1:8787/v1"
echo "(any API key value works). Example with pi:"
echo "  pi --provider opencode-free --model deepseek-v4.1-flash-free"
echo
echo "Optional exit-IP rotation (pick one or more, comma-separate):"
echo "  Tor:            brew install tor && tor &   then OPENCODE_FREE_PROXY=socks5h://127.0.0.1:9050"
echo "  Second machine: python3 teon-proxy.py 8900 there; ssh -L 8899:127.0.0.1:8900 user@host here;"
echo "                  then OPENCODE_FREE_PROXY=http://127.0.0.1:8899"