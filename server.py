#!/usr/bin/env python3
"""
Lightweight localhost server for CU Batch-18 Centralized Archive & Directory.
Serves static files (including `cu_batch_18_prototype.html` at `/`) and provides
JSON + media persistence endpoints saved locally on disk (`./local_storage_db/`).
"""

import base64
import json
import mimetypes
import os
import re
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "local_storage_db"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_FILE = DATA_DIR / "batch18_data.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


class Batch18Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def _send_json(self, status_code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.path = "/cu_batch_18_prototype.html"
            return super().do_GET()

        if parsed.path == "/api/health":
            return self._send_json(200, {"ok": True, "storage": "localhost-disk"})

        if parsed.path == "/api/data":
            if DB_FILE.exists():
                try:
                    data = json.loads(DB_FILE.read_text(encoding="utf-8"))
                    return self._send_json(200, {"ok": True, "hasData": True, "data": data})
                except Exception as exc:
                    return self._send_json(500, {"ok": False, "error": str(exc)})
            return self._send_json(200, {"ok": True, "hasData": False, "data": None})

        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/data":
            try:
                payload = self._read_json_body()
                data = payload.get("data", payload)
                DB_FILE.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                return self._send_json(200, {"ok": True, "savedAt": int(time.time())})
            except Exception as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})

        if parsed.path == "/api/upload":
            try:
                payload = self._read_json_body()
                data_url = payload.get("dataUrl", "")
                filename = payload.get("filename", "upload")
                match = re.match(r"^data:([^;]+);base64,(.+)$", data_url, re.DOTALL)
                if not match:
                    return self._send_json(400, {"ok": False, "error": "Invalid dataUrl"})
                mime_type, b64_content = match.groups()
                ext = mimetypes.guess_extension(mime_type) or Path(filename).suffix or ".bin"
                safe_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(filename).stem)[:40] or "media"
                out_name = f"{int(time.time() * 1000)}_{safe_stem}{ext}"
                out_path = UPLOADS_DIR / out_name
                out_path.write_bytes(base64.b64decode(b64_content))
                rel_url = f"local_storage_db/uploads/{out_name}"
                return self._send_json(200, {"ok": True, "url": rel_url})
            except Exception as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})

        return self._send_json(404, {"ok": False, "error": "Not found"})


def main():
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Batch18Handler)
    print(f"CU Batch-18 Server running at http://localhost:{port}")
    print(f"Local persistence directory: {DATA_DIR}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
        server.server_close()


if __name__ == "__main__":
    main()
