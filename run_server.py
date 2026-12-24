#!/usr/bin/env python3
"""
Launcher for LiDAR Contour Studio Application Server
Runs on Windows and Linux. Local-only by default; use --lan to serve tablets and mobile devices.
"""

import argparse
import os
import socket

import uvicorn


def get_local_ip():
    """Gets local IP address for tablet/mobile device connection."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def main():
    parser = argparse.ArgumentParser(description="LiDAR Contour Studio server")
    parser.add_argument("--lan", action="store_true",
                        help="allow tablets and other devices on the network to connect (no login)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    args = parser.parse_args()

    host = "0.0.0.0" if args.lan else os.environ.get("HOST", "127.0.0.1")
    port = args.port
    lan = host not in ("127.0.0.1", "localhost", "::1")

    print("=" * 65)
    print("       LiDAR Contour Studio • Cross-Platform Engine")
    print("=" * 65)
    print(f"[*] Desktop Access (Local):   http://localhost:{port}")
    if lan:
        print(f"[*] Android Tablet / Mobile:  http://{get_local_ip()}:{port}")
        print("[*] PWA Installable:          Open in Chrome & 'Add to Home Screen'")
        print("[!] Any device on this network can browse and upload files. Use trusted networks only.")
    else:
        print("[*] Tablet / Mobile access:   Off (restart with --lan to enable)")
    print("=" * 65)
    print("Starting server... Press Ctrl+C to stop.\n")

    uvicorn.run("app.server.main:app", host=host, port=port, reload=False, log_level="info")

if __name__ == "__main__":
    main()
