import json
import os
import socket
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

START = time.time()
DATA_DIR = os.environ.get("DATA_DIR", "/data")
LOG_FILE = os.path.join(DATA_DIR, "checks.log")


def record_check():
    with open(LOG_FILE, "a") as f:
        f.write(json.dumps({"ts": int(time.time())}) + "\n")


def count_checks():
    try:
        with open(LOG_FILE) as f:
            return sum(1 for _ in f)
    except FileNotFoundError:
        return 0


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/health":
            self.send_error(404)
            return
        record_check()
        body = json.dumps({
            "status": "ok",
            "hostname": socket.gethostname(),
            "uptime_seconds": int(time.time() - START),
            "load_avg": os.getloadavg(),
            "total_checks": count_checks(),
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
