#!/usr/bin/env python3
"""Drive the kind Desk form in headless Chrome through the DevTools protocol."""

import base64
import json
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import ProxyHandler, build_opener

import websocket


ROOT = Path(__file__).resolve().parents[2]
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
BASE = "http://127.0.0.1:18110/"


def browser_check():
    if not CHROME.is_file():
        raise RuntimeError("Chrome is unavailable; use verify-kind.sh for the HTTP smoke test")
    with tempfile.TemporaryDirectory(prefix="landmarkers-kind-chrome-") as profile:
        process = subprocess.Popen(
            [
                str(CHROME),
                "--headless=new",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-gpu",
                "--no-proxy-server",
                "--remote-allow-origins=*",
                "--remote-debugging-port=0",
                f"--user-data-dir={profile}",
                BASE,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            port_file = Path(profile) / "DevToolsActivePort"
            deadline = time.monotonic() + 30
            while not port_file.is_file():
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("Headless Chrome did not start")
                time.sleep(0.2)
            port = int(port_file.read_text().splitlines()[0])
            http = build_opener(ProxyHandler({}))
            with http.open(f"http://127.0.0.1:{port}/json/list", timeout=10) as response:
                pages = json.load(response)
            page = next(item for item in pages if item.get("type") == "page" and item.get("url", "").startswith(BASE))
            ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=20, origin="http://localhost")
            try:
                serial = 0

                def call(method, params=None):
                    nonlocal serial
                    serial += 1
                    ws.send(json.dumps({"id": serial, "method": method, "params": params or {}}))
                    while True:
                        message = json.loads(ws.recv())
                        if message.get("id") == serial:
                            if "error" in message:
                                raise RuntimeError(message["error"])
                            return message.get("result", {})

                def evaluate(expression):
                    result = call("Runtime.evaluate", {"expression": expression, "returnByValue": True})
                    if "exceptionDetails" in result:
                        raise RuntimeError(result["exceptionDetails"])
                    return result.get("result", {}).get("value")

                deadline = time.monotonic() + 30
                while not evaluate(
                    "document.querySelector('#analyze') && !document.querySelector('#analyze').disabled"
                ):
                    if time.monotonic() > deadline:
                        state = evaluate("document.querySelector('#environment')?.textContent")
                        raise RuntimeError(f"Browser form did not become ready: {state}")
                    time.sleep(0.5)
                print("Chrome browser: Desk form enabled after live session configuration")
                evaluate("document.querySelector('#analyze').click()")
                deadline = time.monotonic() + 180
                analysis_id = None
                while not analysis_id:
                    analysis_id = evaluate("document.documentElement.dataset.analysisId || ''")
                    if time.monotonic() > deadline:
                        state = evaluate("document.querySelector('#analysis-state')?.textContent")
                        raise RuntimeError(f"Browser proposal did not render: {state}")
                    time.sleep(0.5)
                assert evaluate("!document.querySelector('#result-body').hidden")
                assert evaluate("!document.querySelector('#chat-open').disabled")
                screenshot = call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})["data"]
                output = ROOT / "var/kubernetes/kind-browser.png"
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(base64.b64decode(screenshot))
                print(f"Chrome browser: proposal rendered, chat enabled; analysis {analysis_id}; screenshot {output}")
            finally:
                ws.close()
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)


if __name__ == "__main__":
    browser_check()
