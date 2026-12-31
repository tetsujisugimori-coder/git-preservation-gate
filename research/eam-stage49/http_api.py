"""Loopback-only transport for the isolated Stage 49 authority."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import socket
import sqlite3

from authority import Authority, Hold
from transfer44 import Rejected, strict_json

MAX_REQUEST = 16384


class Handler(BaseHTTPRequestHandler):
    def log_message(self, _format, *_args):
        # Request and response content contain trial bindings.
        return

    def setup(self):
        self.request.settimeout(8)
        super().setup()

    def reply(self, status, payload):
        encoded = json.dumps(payload, ensure_ascii=True, allow_nan=False).encode("ascii")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except OSError:
            # The authority already decided the transaction. The caller can look it up.
            return

    def do_GET(self):
        self.handle_api({"/v1/readback": ("readback", False)})

    def do_POST(self):
        self.handle_api({"/v1/execute": ("execute", True), "/v1/lookup": ("lookup", True)})

    def handle_api(self, routes):
        if self.path not in routes:
            self.reply(404, {"status": "HOLD", "reason": "ROUTE_NOT_FOUND"})
            return
        auth = self.headers.get_all("Authorization", [])
        if len(auth) != 1 or re.fullmatch(r"Bearer [a-f0-9]{64}", auth[0]) is None:
            self.reply(401, {"status": "HOLD", "reason": "QUALIFICATION_DENIED"})
            return
        token = auth[0][7:]
        operation, has_body = routes[self.path]
        args = [token]
        if has_body:
            length = self.headers.get_all("Content-Length", [])
            if (self.headers.get("Transfer-Encoding") is not None or len(length) != 1
                    or re.fullmatch(r"[0-9]{1,5}", length[0]) is None
                    or not 1 <= int(length[0]) <= MAX_REQUEST
                    or self.headers.get_content_type() != "application/json"):
                self.reply(400, {"status": "HOLD", "reason": "INVALID_BODY"})
                return
            try:
                args.insert(0, strict_json(self.rfile.read(int(length[0]))))
            except (OSError, Rejected):
                self.reply(400, {"status": "HOLD", "reason": "INVALID_BODY"})
                return
        try:
            result = getattr(self.server.authority, operation)(*args)
        except Hold as error:
            reason = str(error)
            status = 403 if reason == "QUALIFICATION_DENIED" else 400 if reason == "INVALID_COMMAND" else 409
            self.reply(status, {"status": "HOLD", "reason": reason})
        except Rejected as error:
            reason = str(error).split(":", 1)[0]
            if re.fullmatch(r"HOLD_N3_[A-Z_]+", reason) is None:
                reason = "CENTRAL_POLICY_OR_REGISTRY_REJECTED"
            self.reply(409, {"status": "HOLD", "reason": reason})
        except (sqlite3.Error, OSError, TypeError, ValueError, KeyError, RecursionError):
            self.reply(503, {"status": "UNKNOWN"})
        else:
            self.reply(200, result)


class Server(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--witness", type=Path, required=True)
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    authority = Authority(args.registry, args.witness)
    with Server(("127.0.0.1", args.port), Handler) as server:
        server.authority = authority
        print(json.dumps({"host": "127.0.0.1", "port": server.server_port}), flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
