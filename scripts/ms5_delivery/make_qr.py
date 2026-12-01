"""Make a printable SVG code for a running public LandmarkersAI Research Desk."""

import argparse
import ipaddress
import json
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

from reportlab.graphics import renderSVG
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import white


def public_origin(value):
    url = urlsplit(value)
    if url.scheme not in {"http", "https"} or not url.hostname:
        raise ValueError("Enter the public HTTP or HTTPS address of the Research Desk.")
    if url.username or url.password or url.query or url.fragment or url.path not in {"", "/"}:
        raise ValueError("Use the public home page URL, without credentials, query or fragment.")
    host = url.hostname.rstrip(".").lower()
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if "." not in host or host.endswith((".localhost", ".local", ".internal")):
            raise ValueError("The address must be reachable from a visitor's phone.") from None
    else:
        if not address.is_global:
            raise ValueError("A private or loopback IP cannot be used for the booth QR.")
    return f"{url.scheme}://{url.netloc}/"


def check_desk(origin):
    with urlopen(origin + "api/config", timeout=15) as response:
        config = json.load(response)
    if config.get("mode") != "live" or "session_ready" not in config:
        raise ValueError("The URL did not return a live Research Desk configuration.")
    with urlopen(origin, timeout=15) as response:
        html = response.read(256_000)
    if b'id="proposal-form"' not in html:
        raise ValueError("The public home page did not return the Research Desk form.")


def save_qr(origin, output):
    size = 288
    drawing = Drawing(size, size)
    drawing.add(Rect(0, 0, size, size, strokeColor=None, fillColor=white))
    drawing.add(QrCodeWidget(origin, barWidth=size, barHeight=size, barLevel="M", barBorder=4))
    output.parent.mkdir(parents=True, exist_ok=True)
    renderSVG.drawToFile(drawing, str(output))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".svg":
            raise ValueError("Use a file name ending in .svg.")
        origin = public_origin(args.url)
        check_desk(origin)
        save_qr(origin, args.output)
    except (ValueError, OSError, URLError) as exc:
        parser.exit(1, f"QR generation stopped. {exc}\n")
    print(f"{args.output} points to {origin}\nOpen it from a phone on cellular and submit a proposal.")


if __name__ == "__main__":
    main()
