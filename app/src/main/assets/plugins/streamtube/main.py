import sys, subprocess, os, json

def run(url):
    # Extract best stream URL via yt-dlp
    cmd = ["yt-dlp", "-g", "-f", "bestvideo[height<=480]+bestaudio/best", url]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return f"Error: {r.stderr.strip()}"
        stream = r.stdout.strip().split("\n")[0]
    except FileNotFoundError:
        return "yt-dlp not found. Install via Termux: pip install yt-dlp"
    except subprocess.TimeoutExpired:
        return "Timeout extracting stream"

    # Build HTML5 player
    html = f"""<html><body style="background:#000;display:flex;
justify-content:center;align-items:center;height:100vh">
<video controls autoplay loop style="max-width:100%;max-height:100%">
<source src="{stream}" type="video/mp4">
</video></body></html>"""

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "player.html")
    with open(out, "w") as f:
        f.write(html)
    return f"Player ready: {out}\nOpen in the in-app browser."

if __name__ == "__main__":
    print(run(sys.argv[1] if len(sys.argv) > 1 else ""))
