"""Serve the React build and the checker API."""

import argparse
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from checker import ROOT, check, read_examples
from semantic import load_local_matcher, semantic_available


BUILD = ROOT / "dist"
MAX_REQUEST_BYTES = 256_000


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BUILD), **kwargs)

    def send_json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/examples":
            self.send_json({**read_examples(), "semanticEnabled": semantic_available()})
        elif path.startswith("/api/"):
            self.send_json({"error": "Endpoint not found."}, 404)
        else:
            super().do_GET()

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/api/check":
            self.send_json({"error": "Endpoint not found."}, 404)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > MAX_REQUEST_BYTES:
                self.send_json({"error": "The policy and answer are too large."}, 413)
                return
            if length <= 0:
                raise ValueError
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, RecursionError):
            self.send_json({"error": "Send a JSON object with a reference and an answer."}, 400)
            return

        if not isinstance(data, dict) or any(
            not isinstance(data.get(field), str) or not data[field].strip()
            for field in ("reference", "answer")
        ):
            self.send_json({"error": "Enter both a reference document and an AI answer."}, 400)
            return

        self.send_json({"results": check(data["reference"], data["answer"])})


def serve(host: str, port: int) -> None:
    if not (BUILD / "index.html").is_file():
        raise SystemExit("Build the frontend first with npm run build, or use npm start.")

    if semantic_available():
        load_local_matcher()

    with ThreadingHTTPServer((host, port), Handler) as server:
        print(f"Listening on http://{host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the demo on localhost.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    serve("127.0.0.1", args.port)


if __name__ == "__main__":
    main()
