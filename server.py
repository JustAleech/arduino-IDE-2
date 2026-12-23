"""Compile server for the web IDE. Needs Python 3 and arduino-cli.
Setup:  arduino-cli core update-index && arduino-cli core install arduino:avr
Run:    python server.py
"""
import base64, io, json, os, pathlib, re, subprocess, tempfile, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BOARDS = {"arduino:avr:uno", "arduino:avr:nano", "arduino:avr:nano:cpu=atmega328old",
          "esp32:esp32:esp32"}

# Your GitHub Pages address (no path, no trailing slash), from the IDE_ORIGIN variable
ORIGIN = os.environ.get("IDE_ORIGIN", "").rstrip("/")

def cli(*args):
    run = subprocess.run(["arduino-cli", *args], capture_output=True, text=True, timeout=180)
    if run.returncode:
        raise RuntimeError(run.stderr or run.stdout)
    return run.stdout

def libraries(action, name):
    if not name or name.startswith("-") or len(name) > 100:
        raise ValueError("Enter a library name")
    found = json.loads(cli("lib", "search", name, "--format", "json")).get("libraries", [])
    if action == "search":
        return {"libs": [{"name": l["name"], "version": l.get("latest", {}).get("version", "")}
                         for l in found[:30]]}
    match = next((l for l in found if l["name"] == name), None)
    if action != "install" or not match:
        raise ValueError("Library not found")
    cli("lib", "install", name)
    includes = match.get("latest", {}).get("provides_includes")
    return {"includes": includes or [name.replace(" ", "_") + ".h"]}

def install_zip(data):
    raw = base64.b64decode(data)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(i.file_size for i in z.infolist()) > 50_000_000:
            raise ValueError("ZIP is too large when unpacked")
        includes = []
        for name in z.namelist():
            parts = name.split("/")[:-1]
            # public headers sit in the library folder or its src folder
            if name.endswith(".h") and (len(parts) <= 1 or parts[1:] == ["src"]):
                includes.append(name.split("/")[-1])
    if not includes:
        raise ValueError("No header file found. Is this an Arduino library ZIP?")
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp, "library.zip")
        path.write_bytes(raw)
        os.environ["ARDUINO_LIBRARY_ENABLE_UNSAFE_INSTALL"] = "true"
        cli("lib", "install", "--zip-path", str(path))
    return {"includes": includes}

def install_missing(header):
    """Install the library that clearly matches a missing header. Returns its name or None."""
    stem = header[:-2]
    found = json.loads(cli("lib", "search", stem, "--format", "json")).get("libraries", [])
    providers = [l["name"] for l in found
                 if header in l.get("latest", {}).get("provides_includes", [])]
    plain = lambda n: n.lower().replace(" ", "").replace("_", "").replace("-", "")
    exact = [l["name"] for l in found if plain(l["name"]) == plain(stem)]
    pick = exact[:1] or (providers if len(providers) == 1 else [])
    if not pick:
        return None
    cli("lib", "install", pick[0])  # also installs its declared dependencies
    return pick[0]

def build(code, fqbn):
    if fqbn not in BOARDS:
        return {"error": "Unsupported board"}
    with tempfile.TemporaryDirectory() as tmp:
        sketch = pathlib.Path(tmp, "sketch")
        sketch.mkdir()
        (sketch / "sketch.ino").write_text(code, encoding="utf-8")
        out = pathlib.Path(tmp, "out")
        installed, tried = [], set()
        while True:
            run = subprocess.run(
                ["arduino-cli", "compile", "--fqbn", fqbn, "--output-dir", str(out), str(sketch)],
                capture_output=True, text=True, timeout=600)
            if not run.returncode:
                if fqbn.startswith("esp32:"):
                    data = (out / "sketch.ino.merged.bin").read_bytes()
                    return {"bin": base64.b64encode(data).decode(), "installed": installed}
                return {"hex": (out / "sketch.ino.hex").read_text(), "installed": installed}
            error = run.stderr or run.stdout
            missing = re.search(r"([\w-]+\.h): No such file", error)
            if not missing or missing[1] in tried or len(tried) >= 8:
                return {"error": error, "installed": installed}
            tried.add(missing[1])
            name = install_missing(missing[1])
            if not name:
                return {"error": error + "\nCould not pick a library for " + missing[1] +
                        ". Search for it or import its ZIP.", "installed": installed}
            installed.append(name)

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body=b""):
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", ORIGIN)
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.reply(204)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if self.headers.get("Origin") != ORIGIN or size > 14_000_000:
                return self.reply(403)
            req = json.loads(self.rfile.read(size))
            if self.path == "/libs":
                result = (install_zip(req["data"]) if req["action"] == "zip"
                          else libraries(req["action"], req["name"]))
            else:
                result = build(req["code"], req["fqbn"])
        except Exception as e:
            result = {"error": str(e)}
        self.reply(200, json.dumps(result).encode())

if not ORIGIN:
    raise SystemExit("Run as: python server.py after setting IDE_ORIGIN (see README.md)")
print("Compile server on http://localhost:8080 for", ORIGIN)
ThreadingHTTPServer(("127.0.0.1", 8080), Handler).serve_forever()
