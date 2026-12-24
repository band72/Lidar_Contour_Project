#!/usr/bin/env python3
"""
Option 1: Standalone Desktop Window Launcher for LiDAR Contour Studio
Runs the local backend server in a background thread and presents the user
with a native desktop application window.
"""

import os
import socket
import sys
import threading
import time
import webbrowser

import uvicorn

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

def ensure_output_streams():
    """Windowed builds have no console, and uvicorn crashes if stdout is None. Log to a file."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/state")
    log_dir = os.path.join(base, "LidarContourStudio", "logs")
    os.makedirs(log_dir, exist_ok=True)
    log = open(os.path.join(log_dir, "app.log"), "a", buffering=1, encoding="utf-8")
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log

def wait_for_server(port, thread, timeout=60):
    """Waits until the server accepts connections; a packaged first start can take several seconds."""
    deadline = time.time() + timeout
    while time.time() < deadline and thread.is_alive():
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return True
        except OSError:
            time.sleep(0.1)
    return False

def get_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('', 0))
    port = s.getsockname()[1]
    s.close()
    return port

def start_server_thread(port):
    from app.server.main import app
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")

def main():
    ensure_output_streams()
    if "--self-test" in sys.argv:
        from app.selftest import run
        sys.exit(run())

    port = get_free_port()
    url = f"http://127.0.0.1:{port}"

    # Start FastAPI server in background daemon thread
    server_thread = threading.Thread(target=start_server_thread, args=(port,), daemon=True)
    server_thread.start()

    if not wait_for_server(port, server_thread):
        print("[ERROR] The local server did not start.", file=sys.stderr)
        sys.exit(1)

    # Try launching with pywebview if installed, otherwise open native desktop browser
    try:
        import webview
        print(f"[*] Launching LiDAR Contour Studio in native desktop window: {url}")
        webview.create_window(
            title="LiDAR Contour Studio • Professional Edition",
            url=url,
            width=1280,
            height=850,
            min_size=(900, 600)
        )
        webview.start()
    except ImportError:
        print(f"[*] Opening LiDAR Contour Studio in default desktop browser: {url}")
        webbrowser.open(url)
        print("\nApplication is running. Press Ctrl+C in this window to exit.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nShutting down LiDAR Contour Studio.")

if __name__ == "__main__":
    main()
