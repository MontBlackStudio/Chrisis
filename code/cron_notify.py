#!/usr/bin/env python3
"""
Chrisis Cron Notify Wrapper

Corre jobs de Chrisis desde cron, guarda logs y avisa por Telegram.
Jobs:
  - stream
  - proactive
  - consolidation

Uso:
  python3 cron_notify.py stream --notify always
  python3 cron_notify.py proactive --notify always
  python3 cron_notify.py consolidation --notify always

Notify modes:
  always = avisa cada ejecución
  errors = solo avisa si falla
  none = no avisa
"""

from __future__ import annotations

import argparse
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_AUTHORIZED_USER_ID


ROOT = Path("/home/chris/chrisis")
CODE = ROOT / "code"
VENV_PYTHON = ROOT / "venv" / "bin" / "python3"
SYSTEM_LOG_DIR = ROOT / "workspace" / "04_LOGS" / "system"


JOBS = {
    "stream": {
        "cmd": [str(VENV_PYTHON), str(CODE / "stream.py")],
        "log": SYSTEM_LOG_DIR / "stream-cron.log",
        "label": "Stream Loop",
    },
    "proactive": {
        "cmd": [str(VENV_PYTHON), str(CODE / "proactive.py")],
        "log": SYSTEM_LOG_DIR / "proactive-cron.log",
        "label": "Proactive Draft",
    },
    "consolidation": {
        "cmd": [str(VENV_PYTHON), str(CODE / "consolidation.py"), "--date", datetime.now().strftime("%Y-%m-%d")],
        "log": SYSTEM_LOG_DIR / "consolidation-cron.log",
        "label": "Nightly Consolidation",
    },
}


def send_telegram(message: str) -> None:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_AUTHORIZED_USER_ID:
        print("[notify] Missing TELEGRAM_BOT_TOKEN or TELEGRAM_AUTHORIZED_USER_ID")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    data = urllib.parse.urlencode({
        "chat_id": TELEGRAM_AUTHORIZED_USER_ID,
        "text": message[:3900],
        "disable_web_page_preview": "true",
    }).encode("utf-8")

    req = urllib.request.Request(url, data=data, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            resp.read()
    except Exception as e:
        print(f"[notify] Telegram failed: {e}")


def run_job(job_name: str, notify: str) -> int:
    if job_name not in JOBS:
        raise SystemExit(f"Unknown job: {job_name}")

    job = JOBS[job_name]
    label = job["label"]
    log_path: Path = job["log"]
    log_path.parent.mkdir(parents=True, exist_ok=True)

    started = datetime.now()
    header = f"\n\n## {started.isoformat(timespec='seconds')} — {job_name}\n"

    result = subprocess.run(
        job["cmd"],
        cwd=str(CODE),
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )

    ended = datetime.now()
    duration = round((ended - started).total_seconds(), 2)

    output = ""
    if result.stdout:
        output += result.stdout.strip()
    if result.stderr:
        output += "\nSTDERR:\n" + result.stderr.strip()

    if not output.strip():
        output = "[no output]"

    with log_path.open("a", encoding="utf-8") as f:
        f.write(header)
        f.write(f"status={result.returncode} duration={duration}s\n\n")
        f.write(output.strip() + "\n")

    status_icon = "✅" if result.returncode == 0 else "❌"

    should_notify = (
        notify == "always"
        or (notify == "errors" and result.returncode != 0)
    )

    if should_notify:
        tail = output.strip()[-900:]
        msg = (
            f"{status_icon} Chrisis cron: {label}\n"
            f"Job: {job_name}\n"
            f"Status: {result.returncode}\n"
            f"Duration: {duration}s\n"
            f"Time: {ended.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
            f"Output:\n{tail}"
        )
        send_telegram(msg)

    print(f"[cron_notify] {job_name} status={result.returncode} duration={duration}s")
    return result.returncode


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("job", choices=sorted(JOBS.keys()))
    parser.add_argument("--notify", choices=["always", "errors", "none"], default="always")
    args = parser.parse_args()

    raise SystemExit(run_job(args.job, args.notify))


if __name__ == "__main__":
    main()
