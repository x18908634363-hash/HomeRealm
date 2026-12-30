#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One-command launcher for 筑境 HomeRealm.

    python3 start.py            # start on 8787 (or the next free port) and open the browser
    python3 start.py --no-browser
    python3 start.py --port 9000

The app is local-only: it binds 127.0.0.1, keeps projects in data/local-projects.json and
uses only the Python standard library. No pip install step is required.
"""
from __future__ import annotations

import argparse
import socket
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import server  # noqa: E402  (local module, intentionally after sys.path setup)


def port_available(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def pick_port(host: str, preferred: int) -> int:
    for port in range(preferred, preferred + 20):
        if port_available(host, port):
            return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def main() -> int:
    parser = argparse.ArgumentParser(description="启动筑境 HomeRealm 本地设计工作台")
    parser.add_argument("--port", type=int, default=8787, help="首选端口（默认 8787）")
    parser.add_argument("--no-browser", action="store_true", help="只启动服务，不自动打开浏览器")
    args = parser.parse_args()

    host = "127.0.0.1"
    port = pick_port(host, args.port)
    httpd = server.ThreadingHTTPServer((host, port), server.Handler)
    url = "http://%s:%d/" % (host, port)

    print("")
    print("  筑境 HomeRealm · 本地设计工作台")
    print("  地址: %s" % url)
    print("  数据: data/local-projects.json")
    print("  说明: 只监听本机；Ctrl+C 停止")
    print("")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
