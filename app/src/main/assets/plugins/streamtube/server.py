#!/usr/bin/env python3
"""StreamTube HTTP server for resolving YouTube stream URLs.

Start this server before using the index.html player:
    python server.py
Then open http://localhost:8080 in the in-app browser.
"""
import http.server
import socketserver
import subprocess
import json
import os
import signal

PORT = 8080
RUNNING = True

def resolve_stream(url):
    """Extract best stream URL via yt-dlp."""
    cmd = ["yt-dlp", "-g", "-f", "bestvideo[height<=480]+bestaudio/best", url]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return {"error": r.stderr.strip()}
        return {"stream": r.stdout.strip().split("\n")[0]}
    except FileNotFoundError:
        return {"error": "yt-dlp not found. Install via Termux: pip install yt-dlp"}
    except subprocess.TimeoutExpired:
        return {"error": "Timeout extracting stream"}

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-type", "text/html")
            self.end_headers()
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html"), "r") as f:
                self.wfile.write(f.read().encode())
        elif self.path == "/resolve":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)
            self.send_response(200)
            self.send_header("Content-type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(resolve_stream(data.get("url", ""))).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt, *args):
        pass

def main():
    global RUNNING
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    try:
        subprocess.run(["yt-dlp", "--version"], capture_output=True, timeout=5)
    except Exception:
        print("Warning: yt-dlp not found in PATH")

    socketserver.TCPServer.allow_reuse_address = True
    server = socketserver.TCPServer(("", PORT), Handler)

    def stop(signum, frame):
        global RUNNING
        RUNNING = False
        server.shutdown()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    print(f"StreamTube server running on http://localhost:{PORT}")
    while RUNNING:
        server.handle_request()
    print("Goodbye!")

if __name__ == "__main__":
    main()
