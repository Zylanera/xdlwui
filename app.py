import os
import sys
import json
import threading
import time
import subprocess
import logging
from datetime import datetime
from pathlib import Path
from flask import Flask, render_template, request, jsonify, send_from_directory
from flask_socketio import SocketIO, emit

app = Flask(__name__)
app.secret_key = os.urandom(24)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

BASE_DIR = Path(__file__).parent
DOWNLOAD_DIR = BASE_DIR / "downloads"
CONFIG_DIR = BASE_DIR / "config"
LOG_DIR = BASE_DIR / "logs"
COOKIES_FILE = CONFIG_DIR / "cookies.txt"
GDL_CONFIG_FILE = CONFIG_DIR / "gallery-dl.conf"
TRACKED_FILE = CONFIG_DIR / "tracked.json"
JOB_STATE_FILE = CONFIG_DIR / "jobs.json"

for d in [DOWNLOAD_DIR, CONFIG_DIR, LOG_DIR]:
    d.mkdir(exist_ok=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

loop_thread = None
loop_running = False
active_jobs = {}


def load_tracked():
    if TRACKED_FILE.exists():
        return json.loads(TRACKED_FILE.read_text())
    return {"bookmarks": True, "accounts": []}


def save_tracked(data):
    TRACKED_FILE.write_text(json.dumps(data, indent=2))


def load_jobs():
    if JOB_STATE_FILE.exists():
        return json.loads(JOB_STATE_FILE.read_text())
    return {}


def save_jobs(data):
    JOB_STATE_FILE.write_text(json.dumps(data, indent=2))


def get_gdl_config():
    return {
        "extractor": {
            "twitter": {
                "cookies": str(COOKIES_FILE),
                "retweets": False,
                "videos": True,
                "filename": "{author[name]}_{id}_{num:>02}.{extension}",
                "directory": ["{author[name]}"],
            }
        },
        "downloader": {
            "part": True,
            "http": {"retries": 3, "timeout": 30},
        },
        "output": {
            "mode": "terminal",
            "progress": True,
        },
        "cache": {
            "file": str(CONFIG_DIR / "cache.sqlite3")
        }
    }


def write_gdl_config():
    GDL_CONFIG_FILE.write_text(json.dumps(get_gdl_config(), indent=2))


def has_cookies():
    return COOKIES_FILE.exists() and COOKIES_FILE.stat().st_size > 100


def emit_log(message, level="info", job_id=None):
    timestamp = datetime.now().strftime("%H:%M:%S")
    payload = {"time": timestamp, "msg": message, "level": level}
    if job_id:
        payload["job_id"] = job_id
    socketio.emit("log", payload)
    logger.info(f"[{level}] {message}")


def run_gdl(args, job_id, label):
    write_gdl_config()
    cmd = [
        sys.executable, "-m", "gallery_dl",
        "--config", str(GDL_CONFIG_FILE),
        "--destination", str(DOWNLOAD_DIR),
        "--write-metadata",
    ] + args

    emit_log(f"Starting: {label}", "info", job_id)
    emit_log(f"Command: {' '.join(cmd)}", "debug", job_id)

    log_file = LOG_DIR / f"{job_id}.log"
    active_jobs[job_id] = {
        "id": job_id,
        "label": label,
        "status": "running",
        "started": datetime.now().isoformat(),
        "log": str(log_file),
    }
    socketio.emit("job_update", active_jobs[job_id])

    try:
        with open(log_file, "w") as lf:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            active_jobs[job_id]["pid"] = proc.pid

            for line in proc.stdout:
                line = line.rstrip()
                if line:
                    lf.write(line + "\n")
                    level = "error" if "error" in line.lower() else "info"
                    emit_log(line, level, job_id)

            proc.wait()
            status = "done" if proc.returncode == 0 else "error"
            active_jobs[job_id]["status"] = status
            active_jobs[job_id]["finished"] = datetime.now().isoformat()
            active_jobs[job_id]["returncode"] = proc.returncode
            socketio.emit("job_update", active_jobs[job_id])
            emit_log(
                f"{'✓' if status == 'done' else '✗'} {label} finished (code {proc.returncode})",
                status, job_id
            )

    except Exception as e:
        active_jobs[job_id]["status"] = "error"
        active_jobs[job_id]["error"] = str(e)
        socketio.emit("job_update", active_jobs[job_id])
        emit_log(f"Error in {label}: {e}", "error", job_id)

    return active_jobs[job_id]["status"]


def loop_worker(interval_minutes):
    global loop_running
    emit_log(f"Auto-loop started – Interval: {interval_minutes} min", "info")
    while loop_running:
        tracked = load_tracked()
        job_id = f"loop_{int(time.time())}"

        if tracked.get("bookmarks"):
            run_gdl(["https://twitter.com/i/bookmarks"], job_id + "_bm", "Bookmarks")

        for account in tracked.get("accounts", []):
            if not loop_running:
                break
            jid = f"loop_{int(time.time())}_{account}"
            run_gdl(
                [f"https://twitter.com/{account}/media"],
                jid,
                f"Account @{account}"
            )

        if not loop_running:
            break

        emit_log(f"Waiting {interval_minutes} min until next cycle...", "info")
        for _ in range(interval_minutes * 60):
            if not loop_running:
                break
            time.sleep(1)

    emit_log("Auto-loop stopped.", "info")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    return jsonify({
        "has_cookies": has_cookies(),
        "loop_running": loop_running,
        "tracked": load_tracked(),
        "jobs": list(active_jobs.values())[-20:],
        "downloads": get_download_stats(),
    })


@app.route("/api/cookies", methods=["POST"])
def api_save_cookies():
    data = request.json
    cookie_text = data.get("cookies", "").strip()
    if not cookie_text:
        return jsonify({"ok": False, "error": "No cookies provided"}), 400

    if not cookie_text.startswith("# "):
        lines = ["# Netscape HTTP Cookie File", "# https://curl.se/docs/http-cookies.html", ""]
        for part in cookie_text.split(";"):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                lines.append(f".twitter.com\tTRUE\t/\tTRUE\t0\t{k.strip()}\t{v.strip()}")
                lines.append(f".x.com\tTRUE\t/\tTRUE\t0\t{k.strip()}\t{v.strip()}")
        cookie_text = "\n".join(lines)

    COOKIES_FILE.write_text(cookie_text)
    return jsonify({"ok": True, "msg": "Cookies saved"})


@app.route("/api/cookies/clear", methods=["POST"])
def api_clear_cookies():
    if COOKIES_FILE.exists():
        COOKIES_FILE.unlink()
    return jsonify({"ok": True})


@app.route("/api/download/bookmarks", methods=["POST"])
def api_download_bookmarks():
    if not has_cookies():
        return jsonify({"ok": False, "error": "No cookies configured"}), 400
    job_id = f"bm_{int(time.time())}"
    t = threading.Thread(
        target=run_gdl,
        args=(["https://twitter.com/i/bookmarks"], job_id, "Bookmarks"),
        daemon=True
    )
    t.start()
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/api/download/account", methods=["POST"])
def api_download_account():
    if not has_cookies():
        return jsonify({"ok": False, "error": "No cookies configured"}), 400
    data = request.json
    account = data.get("account", "").strip().lstrip("@")
    mode = data.get("mode", "media")
    if not account:
        return jsonify({"ok": False, "error": "Account missing"}), 400

    url_map = {
        "media": f"https://twitter.com/{account}/media",
        "timeline": f"https://twitter.com/{account}",
        "likes": f"https://twitter.com/{account}/likes",
    }
    url = url_map.get(mode, url_map["media"])
    job_id = f"acc_{account}_{int(time.time())}"
    t = threading.Thread(
        target=run_gdl,
        args=([url], job_id, f"@{account} ({mode})"),
        daemon=True
    )
    t.start()
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/api/download/url", methods=["POST"])
def api_download_url():
    if not has_cookies():
        return jsonify({"ok": False, "error": "No cookies configured"}), 400
    data = request.json
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"ok": False, "error": "URL missing"}), 400
    job_id = f"url_{int(time.time())}"
    t = threading.Thread(
        target=run_gdl,
        args=([url], job_id, f"URL: {url[:50]}"),
        daemon=True
    )
    t.start()
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/api/loop/start", methods=["POST"])
def api_loop_start():
    global loop_thread, loop_running
    if not has_cookies():
        return jsonify({"ok": False, "error": "No cookies configured"}), 400
    if loop_running:
        return jsonify({"ok": False, "error": "Loop already running"}), 400

    data = request.json or {}
    interval = int(data.get("interval", 30))
    loop_running = True
    loop_thread = threading.Thread(
        target=loop_worker, args=(interval,), daemon=True
    )
    loop_thread.start()
    return jsonify({"ok": True, "interval": interval})


@app.route("/api/loop/stop", methods=["POST"])
def api_loop_stop():
    global loop_running
    loop_running = False
    return jsonify({"ok": True})


@app.route("/api/tracked", methods=["GET"])
def api_get_tracked():
    return jsonify(load_tracked())


@app.route("/api/tracked", methods=["POST"])
def api_save_tracked():
    data = request.json
    save_tracked(data)
    return jsonify({"ok": True})


@app.route("/api/tracked/account/add", methods=["POST"])
def api_add_account():
    data = request.json
    account = data.get("account", "").strip().lstrip("@")
    if not account:
        return jsonify({"ok": False, "error": "Account missing"}), 400
    tracked = load_tracked()
    if account not in tracked["accounts"]:
        tracked["accounts"].append(account)
        save_tracked(tracked)
    return jsonify({"ok": True, "tracked": tracked})


@app.route("/api/tracked/account/remove", methods=["POST"])
def api_remove_account():
    data = request.json
    account = data.get("account", "").strip().lstrip("@")
    tracked = load_tracked()
    tracked["accounts"] = [a for a in tracked["accounts"] if a != account]
    save_tracked(tracked)
    return jsonify({"ok": True, "tracked": tracked})


@app.route("/api/files")
def api_files():
    folder = request.args.get("folder", "")
    path = DOWNLOAD_DIR / folder
    if not path.exists() or not path.is_dir():
        path = DOWNLOAD_DIR

    items = []
    for p in sorted(path.iterdir()):
        stat = p.stat()
        items.append({
            "name": p.name,
            "is_dir": p.is_dir(),
            "size": stat.st_size,
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "path": str(p.relative_to(DOWNLOAD_DIR)),
        })
    return jsonify({"folder": str(path.relative_to(DOWNLOAD_DIR)), "items": items})


@app.route("/downloads/<path:filename>")
def serve_download(filename):
    return send_from_directory(DOWNLOAD_DIR, filename)


def get_download_stats():
    total_files = 0
    total_size = 0
    folders = 0
    for p in DOWNLOAD_DIR.rglob("*"):
        if p.is_file():
            total_files += 1
            total_size += p.stat().st_size
        elif p.is_dir():
            folders += 1
    return {
        "files": total_files,
        "folders": folders,
        "size_bytes": total_size,
        "size_human": human_size(total_size),
    }


def human_size(b):
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} PB"


@app.route("/api/log/<job_id>")
def api_job_log(job_id):
    log_file = LOG_DIR / f"{job_id}.log"
    if log_file.exists():
        return log_file.read_text()
    return "", 404


if __name__ == "__main__":
    write_gdl_config()
    print("X/Twitter Downloader running at http://localhost:5000")
    socketio.run(app, host="0.0.0.0", port=5000, debug=False, allow_unsafe_werkzeug=True)
