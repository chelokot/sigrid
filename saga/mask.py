import fcntl
import os
import struct
import sys
from base64 import b64encode
from functools import partial
from hashlib import sha1
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 8472
SIZE = 1280, 720
ORIGIN = f"http://127.0.0.1:{PORT}"
OUTPUT, YUYV, PLAIN, SRGB = 2, int.from_bytes(b"YUYV", "little"), 1, 8
SET_FORMAT = 0xC0D05605
SALT, CLOSE = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11", 8


def camera(path):
    device = os.open(path, os.O_RDWR)
    width, height = SIZE
    picture = struct.pack("<8I", width, height, YUYV, PLAIN, width * 2, width * height * 2, SRGB, 0)
    fcntl.ioctl(device, SET_FORMAT, struct.pack("<II", OUTPUT, 0) + picture.ljust(200, b"\0"))
    return device


class Mask(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    extensions_map = SimpleHTTPRequestHandler.extensions_map | {".mjs": "text/javascript", ".wasm": "application/wasm"}

    def do_GET(self):
        if self.path == "/camera":
            self.film()
        else:
            super().do_GET()

    def film(self):
        if self.headers["Origin"] != ORIGIN:
            return self.send_error(403)
        accept = sha1((self.headers["Sec-WebSocket-Key"] + SALT).encode()).digest()
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", b64encode(accept).decode())
        self.end_headers()
        self.close_connection = True
        device = camera(self.server.path)
        try:
            while picture := self.message():
                os.write(device, picture)
                self.wfile.write(b"\x82\x01\x01")
        finally:
            os.close(device)

    def message(self):
        parts, last = [], False
        while not last:
            head = self.rfile.read(2)
            if len(head) < 2 or head[0] & 15 == CLOSE:
                return None
            last, size = head[0] & 128, head[1] & 127
            if size > 125:
                size = int.from_bytes(self.rfile.read(2 if size == 126 else 8))
            mask, body = self.rfile.read(4), self.rfile.read(size)
            key = int.from_bytes((mask * (size // 4 + 1))[:size])
            parts.append((int.from_bytes(body) ^ key).to_bytes(size))
        return b"".join(parts)

    def log_message(self, *_):
        pass


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(request, client_address)


if __name__ == "__main__":
    server = Server(("127.0.0.1", PORT), partial(Mask, directory=Path(__file__).resolve().parents[1]))
    server.path = sys.argv[1]
    server.serve_forever()
