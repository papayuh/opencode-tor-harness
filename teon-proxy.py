#!/usr/bin/env python3
"""Minimal HTTP CONNECT proxy for the opencode-free rotation hop.
Run on your second machine: python3 teon-proxy.py [port]
Tunnel from the main machine: ssh -f -N -L 8899:127.0.0.1:<port> user@second-machine
Then start the shim with OPENCODE_FREE_PROXY=http://127.0.0.1:8899
"""
import socket
import sys
import threading

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8899


def pipe(a, b):
    try:
        while True:
            d = a.recv(65536)
            if not d:
                break
            b.sendall(d)
    except OSError:
        pass
    finally:
        try:
            b.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def handle(c):
    try:
        c.settimeout(120)
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = c.recv(65536)
            if not chunk:
                return
            data += chunk
        line = data.split(b"\r\n")[0].decode()
        if not line.startswith("CONNECT"):
            c.close()
            return
        host, port = line.split()[1].rsplit(":", 1)
        up = socket.create_connection((host, int(port)), timeout=30)
        c.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        threading.Thread(target=pipe, args=(c, up), daemon=True).start()
        threading.Thread(target=pipe, args=(up, c), daemon=True).start()
    except Exception:
        try:
            c.close()
        except OSError:
            pass


s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", PORT))
s.listen(64)
print(f"teon CONNECT proxy up on {PORT}", flush=True)
while True:
    c, _ = s.accept()
    threading.Thread(target=handle, args=(c,), daemon=True).start()