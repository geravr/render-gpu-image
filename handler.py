"""RunPod Serverless worker: receive a project, run one render command, hand back the MP4.

Job input:
  token             random secret, 32+ characters; part of every file URL
  cmd               bash command, run inside the unpacked project; it must write out.mp4
  upload_timeout    seconds to wait for the project (default 180)
  render_timeout    seconds allowed for cmd (default 1200)
  download_timeout  seconds to wait for the MP4 to be fetched (default 120)

While the job is IN_PROGRESS the client talks to https://<workerId>-8000.proxy.runpod.net/<token>/
  PUT video.tar.gz   the project
  GET render.log     output of cmd so far
  GET out.mp4        404 until cmd has finished successfully
The worker's disk is discarded, so the MP4 must be fetched before the job ends.
"""

import http.server
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time

import runpod

PORT = int(os.environ.get("RENDER_PORT", "8000"))
WORK = os.environ.get("RENDER_WORK", "/work")


class Files(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, root, token):
        super().__init__(("0.0.0.0", PORT), Handler)
        self.root, self.token = root, token
        self.uploaded = threading.Event()
        self.rendered = threading.Event()
        self.downloaded = threading.Event()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _name(self):
        parts = self.path.split("?")[0].split("/")
        if len(parts) == 3 and parts[1] == self.server.token:
            return parts[2]
        return None

    def _reply(self, status, length=0):
        self.send_response(status)
        self.send_header("Content-Length", str(length))
        self.end_headers()

    def do_PUT(self):
        length = self.headers.get("Content-Length")
        if self._name() != "video.tar.gz" or length is None or self.server.uploaded.is_set():
            return self._reply(404)
        left = int(length)
        fd, part = tempfile.mkstemp(dir=self.server.root)
        with os.fdopen(fd, "wb") as out:
            while left > 0:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    break
                out.write(chunk)
                left -= len(chunk)
        if left:
            os.unlink(part)
            return
        os.replace(part, os.path.join(self.server.root, "video.tar.gz"))
        self.server.uploaded.set()
        self._reply(200)

    def do_GET(self):
        name = self._name()
        if name not in ("out.mp4", "render.log"):
            return self._reply(404)
        if name == "out.mp4" and not self.server.rendered.is_set():
            return self._reply(404)
        path = os.path.join(self.server.root, name)
        if not os.path.isfile(path):
            return self._reply(404)
        with open(path, "rb") as src:
            left = os.fstat(src.fileno()).st_size
            self._reply(200, left)
            while left:
                chunk = src.read(min(left, 1 << 20))
                if not chunk:
                    return
                self.wfile.write(chunk)
                left -= len(chunk)
        if name == "out.mp4":
            self.server.downloaded.set()


def run(cmd, cwd, log, timeout):
    env = {k: v for k, v in os.environ.items() if k != "RUNPOD_AI_API_KEY"}
    proc = subprocess.Popen(["bash", "-c", cmd], cwd=cwd, env=env, stdout=log,
                            stderr=subprocess.STDOUT, start_new_session=True)
    try:
        return proc.wait(timeout=timeout)
    finally:
        # Also reaps browsers that outlive the command, so a warm worker starts clean.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def tail(path, size=4000):
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - size))
        return f.read().decode("utf-8", "replace")


def handler(job):
    data = job["input"]
    token, cmd = data.get("token"), data.get("cmd")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        return {"error": "input.token must be 32 to 128 characters of A-Z a-z 0-9 _ -"}
    if not isinstance(cmd, str) or not cmd.strip():
        return {"error": "input.cmd must be a non-empty string"}

    os.makedirs(WORK, exist_ok=True)
    root = tempfile.mkdtemp(dir=WORK)
    server = Files(root, token)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        start = time.time()
        if not server.uploaded.wait(data.get("upload_timeout", 180)):
            return {"error": "no project was uploaded in time"}
        upload_wait = time.time() - start

        subprocess.run(["tar", "xzf", "video.tar.gz"], cwd=root, check=True)
        log_path = os.path.join(root, "render.log")
        start = time.time()
        with open(log_path, "wb") as log:
            try:
                code = run(cmd, root, log, data.get("render_timeout", 1200))
            except subprocess.TimeoutExpired:
                return {"error": "render timed out\n" + tail(log_path)}
        render_s = time.time() - start

        video = os.path.join(root, "out.mp4")
        if code != 0 or not os.path.isfile(video):
            return {"error": f"render failed with exit code {code}\n" + tail(log_path)}
        server.rendered.set()
        return {
            "bytes": os.path.getsize(video),
            "upload_wait_s": round(upload_wait, 1),
            "render_s": round(render_s, 1),
            "downloaded": server.downloaded.wait(data.get("download_timeout", 120)),
            "log_tail": tail(log_path, 1500),
        }
    finally:
        server.shutdown()
        server.server_close()
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    runpod.serverless.start({"handler": handler})
