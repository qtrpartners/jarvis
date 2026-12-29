"""Task-scoped CONNECT relay for exact private TLS origins; never decrypts TLS."""

import http.server
import select
import socket
import threading
import time


def create(bind, port, target, hosts):
    allowed = frozenset(hosts)
    slots = threading.BoundedSemaphore(128)

    class Relay(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_CONNECT(self):
            if self.path not in {host + ":443" for host in allowed}:
                self.send_error(403)
                return
            if not slots.acquire(blocking=False):
                self.send_error(503)
                return
            try:
                with socket.create_connection(target, timeout=5) as upstream:
                    self.send_response(200, "Connection established")
                    self.end_headers()
                    deadline = time.monotonic() + 900
                    while time.monotonic() < deadline:
                        readable, _, failed = select.select(
                            [self.connection, upstream],
                            [],
                            [self.connection, upstream],
                            1,
                        )
                        if failed:
                            break
                        for source in readable:
                            data = source.recv(65536)
                            if not data:
                                return
                            (
                                upstream
                                if source is self.connection
                                else self.connection
                            ).sendall(data)
            except (OSError, TimeoutError):
                pass
            finally:
                slots.release()

    server = http.server.ThreadingHTTPServer((bind, port), Relay)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def close(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)
