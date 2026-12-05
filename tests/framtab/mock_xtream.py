#!/usr/bin/env python3
"""Tiny mock Xtream Codes server for testing FramTab.

  python3 mock_xtream.py [port]     (default 8765)

Valid login: user "demo", password "p@ss word" (exercises URL quoting).
Also serves /playlist.m3u (the sample playlist next to this file).
"""
import json
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
USER, PASS = "demo", "p@ss word"

LIVE_CATS = [{"category_id": "1", "category_name": "News"}, {"category_id": "2", "category_name": "Sports"}]
LIVE = [
    {"stream_id": 101, "name": "World News", "category_id": "1"},
    {"stream_id": 102, "name": "Business Live", "category_id": "1"},
    {"stream_id": 201, "name": "Football 24", "category_id": "2"},
    {"stream_id": 999, "name": "Uncategorised", "category_id": None},
]
VOD_CATS = [{"category_id": "10", "category_name": "Action"}]
VOD = [
    {"stream_id": 501, "name": "The Long Road", "category_id": "10", "container_extension": "mkv"},
    {"stream_id": 502, "name": "Night Run", "category_id": "10"},
]


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("mock: " + fmt % args + "\n")

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path == "/playlist.m3u":
            with open(os.path.join(HERE, "sample.m3u"), "rb") as f:
                return self.send(200, f.read(), "audio/x-mpegurl")
        if u.path != "/player_api.php":
            return self.send(404, {"error": "not found"})
        if q.get("username") != USER or q.get("password") != PASS:
            return self.send(200, {"user_info": {"auth": 0}})
        action = q.get("action")
        if not action:
            return self.send(200, {"user_info": {"auth": 1, "username": USER, "status": "Active",
                                                 "exp_date": "1893456000"},
                                   "server_info": {"url": "127.0.0.1", "port": "8765"}})
        table = {"get_live_categories": LIVE_CATS, "get_live_streams": LIVE,
                 "get_vod_categories": VOD_CATS, "get_vod_streams": VOD}
        return self.send(200, table.get(action, []))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
