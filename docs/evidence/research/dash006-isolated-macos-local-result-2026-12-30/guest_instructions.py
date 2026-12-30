"""Guest-only static command delivery; never enables host clipboard sharing."""

import html
import json
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STOP = threading.Event()


def main():
    runtime = json.loads((ROOT / "runtime.json").read_text())
    command = (ROOT / "RUN-BY-VM-KEYBOARD.txt").read_text()
    page = (
        "<!doctype html><title>DASH006 guest setup</title><h1>Task guest adapter</h1>"
        "<p>Copy this command inside this guest, then open Terminal and paste it. "
        "Enter the task password only in the guest. Leave this Terminal open.</p>"
        '<textarea id="cmd" rows="8" cols="110" readonly>' + html.escape(command) + "</textarea>"
        "<p><button onclick=\"document.getElementById('cmd').select()\">Select command</button>"
        " Then press Command-C inside the guest, switch to Terminal, and Command-V.</p>"
        "<p>This changes only this task guest. "
        "Host trust, proxy and clipboard sharing stay unchanged.</p>"
    ).encode()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            if self.client_address[0] not in {"10.211.55.2", "10.211.55.5"} or self.path != "/":
                self.send_error(403)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

    server = ThreadingHTTPServer(("10.211.55.2", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    value = {
        "port": server.server_port,
        "pid": __import__("os").getpid(),
        "deadline_epoch": runtime["work_deadline_epoch"],
        "guest_IP_only": True,
    }
    (ROOT / "guest-instructions-server.json").write_text(json.dumps(value, indent=2) + "\n")
    print("Guest command page ready on port " + str(server.server_port), flush=True)
    while not STOP.wait(1) and time.time() < runtime["work_deadline_epoch"]:
        pass
    server.shutdown()
    server.server_close()
    (ROOT / "guest-instructions-cleanup.json").write_text('{"listener_closed":true}\n')


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    main()
