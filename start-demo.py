"""Open the browser edition locally using the Python standard library."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser


class Static(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".mjs":"text/javascript", ".js":"text/javascript",
                      ".wasm":"application/wasm"}


if __name__ == "__main__":
    docs = Path(__file__).resolve().parent / "docs"
    handler = partial(Static, directory=str(docs))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as srv:
        url = f"http://127.0.0.1:{srv.server_port}/"
        print("BLINDFOLD", url, "\nKeep this window open. Press Ctrl+C to stop.")
        webbrowser.open(url)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
