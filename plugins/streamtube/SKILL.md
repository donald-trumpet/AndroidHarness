# StreamTube Plugin

A YouTube stream extraction and playback plugin for AndroidHarness.

## What it does

- Extracts stream URLs from YouTube using `yt-dlp`
- Serves an HTML5 video player for playback
- Can open streams in Android's native player via intent
- Works offline with pre-resolved URLs

## Setup

1. Install yt-dlp in Termux: `pip install yt-dlp`
2. Ensure the plugin folder is accessible from AndroidHarness
3. The plugin provides:
   - `main.py` - CLI entry point to resolve and serve streams
   - `index.html` - HTML5 player UI
   - `server.py` - HTTP endpoint for URL resolution

## Usage

### CLI Mode
```bash
python main.py <youtube-url>
```
This will:
1. Extract the best stream URL for mobile (480p max)
2. Write `player.html` to `/storage/emulated/0/AndroidHarness/plugins/streamtube/player.html`
3. Output the path to open in WebView

### Web Mode
Start a local server and open `index.html`:
```bash
python server.py
# Then open http://localhost:8080 in WebView
```

### Native Integration
The plugin can fire an Android Intent to open the stream in the native player:
```python
android.intent.open(stream_url)
```

## Files

- `main.py` - Core script for stream extraction and player generation
- `index.html` - HTML5 video player UI with URL input
- `server.py` - HTTP server for resolving URLs (starts on port 8080)

## Configuration

No configuration needed. The plugin works out-of-the-box after yt-dlp installation.

## Notes

- Designed for 2 GB RAM / 32-bit devices
- Stream quality capped at 480p for performance
- Falls back to audio-only if video fails
