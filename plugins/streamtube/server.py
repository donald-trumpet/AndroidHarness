#!/usr/bin/env python3
"""StreamTube HTTP server for resolving YouTube stream URLs.

Start this server before using the index.html player:
    python server.py
Then open http://localhost:8080 in your WebView.
"""
import http.server
import socketserver
import subprocess
import sys
import json
import os
import signal
import threading

PORT = 8080
RUNNING = True

def resolve_stream(url):
    """Extract best stream URL via yt-dlp."""
    cmd = ["yt-dlp", "-g", "-f", "bestvideo[height<=480]+bestaudio/best", url]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return {"error": r.stderr.strip()}
        stream = r.stdout.strip().split("\n")[0]
        return {"stream": stream}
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
            with open("index.html", "r") as f:
                self.wfile.write(f.read().encode())
        elif self.path == "/resolve":
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length)
            data = json.loads(body)
            url = data.get("url", "")
            result = resolve_stream(url)
            self.send_response(200)
            self.send_header("Content-type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(result).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        # Suppress default logging for cleaner output
        pass

def main():
    global RUNNING
    os.chdir(os.path.dirname(os.path.abspath(__file__)) + "/../..")
    
    # Check yt-dlp availability
    try:
        subprocess.run(["yt-dlp", "--version"], capture_output=True, timeout=5)
    except:
        print("Warning: yt-dlp not found in PATH")
    
    server = socketserver.TCPServer(("", PORT), Handler)
    server.allow_reuse_address = True
    
    # Handle Ctrl-C gracefully
    def signal_handler(sig, frame):
        global RUNNING
        RUNNING = False
        server.shutdown()
        print("\nServer stopped.")
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    print(f"StreamTube server running on http://localhost:{PORT}")
    print("Open index.html in WebView to use the player.")
    
    while RUNNING:
        server.handle_request()
    
    print("Goodbye!")

if __name__ == "__main__":
    main()
