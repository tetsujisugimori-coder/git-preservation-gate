"""Transport implementing the Stage 48 SRL TransferClient authority interface."""

from http.client import HTTPConnection, HTTPException
import json

from transfer_contract import Hold, encode


class HttpAuthority:
    def __init__(self, port, *, timeout=10):
        self.port = port
        self.timeout = timeout

    def _call(self, operation, credential, command=None):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
        headers = {"Authorization": "Bearer " + credential}
        body = None
        if command is not None:
            headers["Content-Type"] = "application/json"
            body = encode(command).encode("ascii")
        try:
            connection.request("GET" if body is None else "POST", "/v1/" + operation, body, headers)
            reply = connection.getresponse()
            raw = reply.read(131073)
            if len(raw) > 131072 or reply.status >= 500:
                raise OSError("central authority unavailable")
            decoded = json.loads(raw)
            if reply.status != 200:
                if type(decoded) is not dict or decoded.get("status") != "HOLD":
                    raise OSError("central response invalid")
                raise Hold(decoded.get("reason", "CENTRAL_HOLD"))
            return decoded
        except (HTTPException, UnicodeError, ValueError) as error:
            raise OSError("central response unavailable") from error
        finally:
            connection.close()

    def execute(self, command, credential):
        return self._call("execute", credential, command)

    def lookup(self, command, credential):
        return self._call("lookup", credential, command)

    def readback(self, credential):
        return self._call("readback", credential)
