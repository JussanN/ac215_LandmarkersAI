#!/usr/bin/env python3
"""Optional single foreground launcher for the same four local services."""
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

RUN = Path(__file__).with_name("run.sh")
PORTS = (18000, 18001, 18080, 18100)

def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False

def terminate(_number, _frame):
    raise KeyboardInterrupt

def main():
    occupied = [str(p) for p in PORTS if listening(p)]
    if occupied:
        print("Local port(s) already in use: " + ", ".join(occupied) +
              ". Reuse the running terminals or stop those services before using all.", file=sys.stderr)
        return 1
    children = {}
    def start(name, *args):
        children[name] = subprocess.Popen(["bash", str(RUN), name, *args], start_new_session=True)
    def check_children():
        for name, child in children.items():
            status = child.poll()
            if status is not None:
                raise RuntimeError(f"{name} exited ({status}). See its messages above.")
    signal.signal(signal.SIGTERM, terminate)
    try:
        start("rag")
        start("upstream", "--refresh")
        # The upstream launcher may be creating the Python environment shared with Desk.
        while not listening(18080):
            check_children()
            time.sleep(0.5)
        start("desk")
        print("When RAG prints Ready, run 'bash scripts/ms4-desk/run.sh check' in another terminal.", flush=True)
        while True:
            check_children()
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    finally:
        for child in children.values():
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for child in children.values():
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                print(f"Stopping owned service group {child.pid} after shutdown timed out.", file=sys.stderr)
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()

if __name__ == "__main__":
    sys.exit(main())
