"""Check the running Qwen4 deployment over HTTPS without generating text."""

import argparse
from http.client import HTTPSConnection
import json
from pathlib import Path
from urllib.parse import urlsplit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", help="HTTPS origin of the public Caddy site")
    parser.add_argument("--key-file", type=Path, help="file containing a bare Qwen4 bearer key")
    args = parser.parse_args()
    origin = urlsplit(args.origin)
    if (origin.scheme != "https" or not origin.hostname or origin.username is not None
            or origin.path not in ("", "/") or origin.query or origin.fragment):
        parser.error("enter a bare HTTPS origin")

    def check(path, expected, method="GET", headers=None):
        connection = HTTPSConnection(origin.hostname, origin.port, timeout=15)
        try:
            connection.request(method, path, body=b"{}" if method == "POST" else None, headers=headers or {})
            response = connection.getresponse()
            if response.status != expected:
                raise SystemExit(f"{method} {path}: expected {expected}, received {response.status}")
            print(f"{method} {path}: {response.status}")
            return response.read(1024 * 1024)
        finally:
            connection.close()

    check("/health", 200)
    check("/", 200)
    check("/?search=1", 200)
    check("/context", 200)
    check("/context/style.css", 200)
    check("/context/app.js", 200)
    pool = json.loads(check("/context/status", 200))["qwen4_slots"]
    if pool.get("slots") != [{"id": 0, "capacity": 131072}]:
        raise SystemExit("The public context pool has no verified 131,072-token slot reading.")
    for path in ("/health?include_slots", "/slots", "/metrics", "/list"):
        check(path, 404)
    check("/v1/models", 401)
    check("/context/clear", 401, "POST", {"Content-Type": "application/json"})
    if args.key_file:
        key = args.key_file.read_text().strip()
        if not key:
            parser.error("the key file is empty")
        headers = {"Authorization": f"Bearer {key}"}
        models = json.loads(check("/v1/models", 200, headers=headers))["data"]
        if not any(item["id"] == "qwen4-35b-a3b-q5" for item in models):
            raise SystemExit("The expected Qwen4 model ID is missing.")
        # A valid key reaches content-type validation without clearing the cache.
        check("/context/clear", 415, "POST", {**headers, "Content-Type": "text/plain"})


if __name__ == "__main__":
    main()
