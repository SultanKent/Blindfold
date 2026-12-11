"""Export a portable Relate example or serve the lab with live graph queries."""
import argparse
import json
import tempfile
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import relate

from blindfold import ROOT, QUERY, audit, encode, read_csv

EXAMPLE = ROOT / "example"


def query(disabled=()):
    db = relate.connect(str(EXAMPLE / "before.rl"))
    try:
        sql = QUERY.replace("RETURN", "".join(
            f"AND x.idx <> {int(i)} AND z.idx <> {int(i)} " for i in disabled
        ) + "RETURN")
        paths = [dict(row) for row in db.execute(sql)]
        return sorted(paths, key=lambda p: (p["probe"], p["via"]))
    finally:
        db.close()


def export():
    ids = {}
    train, valid = [encode(read_csv(EXAMPLE / name), ids)
                    for name in ("train.csv", "validation.csv")]
    with tempfile.TemporaryDirectory() as tmp:
        audit(train, valid, Path(tmp))
        for name in ("before.rl", "after.rl"):
            (EXAMPLE / name).write_bytes((Path(tmp) / name).read_bytes())
    data = {"questions": list(ids), "paths": query()}
    (ROOT / "docs" / "example.js").write_text(
        "window.example = " + json.dumps(data, indent=2) + ";\n", encoding="utf-8")


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/api/paths":
            values = parse_qs(url.query).get("off", [])
            if len(values) > 8 or any(s not in "01234567" or len(s) != 1 for s in values):
                return self.send_error(400)
            payload = json.dumps(query(values)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        super().do_GET()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    if args.export:
        export()
    else:
        handler = partial(Handler, directory=str(ROOT / "docs"))
        with HTTPServer(("127.0.0.1", 8765), handler) as srv:
            print("Live lab at http://127.0.0.1:8765/?live=1")
            srv.serve_forever()
