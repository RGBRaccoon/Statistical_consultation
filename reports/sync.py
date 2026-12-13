"""보고서 복사본을 양방향으로 동기화한다. 양쪽이 다르게 수정되면 원본을 보존한다."""
import argparse
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
STATE = ROOT / ".tmp/report-sync/state.json"
FILES = {
    "01_1차_발표.md": "stock/results/first_presentation/REPORT.md",
    "02_장세별_전략.md": "stock/results/regimes/REPORT.md",
    "03_후속_실험_계획.md": "stock/STRATEGY_FOLLOWUP_PLAN.md",
    "04_전략별_모의매매.md": "stock/results/report.md",
    "05_매매_타이밍.md": "stock/results/timing_report.md",
    "06_거래량_급증.md": "stock/results/volume_events.md",
    "07_수집_표본_검증.md": "stock/results/first_presentation_pilot.md",
    "08_발표_계산_기준.md": "stock/FIRST_PRESENTATION_DEFINITIONS.md",
    "09_전략_실험_설계.md": "stock/STRATEGY_STUDY_PLAN.md",
    "장세별_전략_비교.xlsx": "stock/results/regimes/comparison.xlsx",
    "매매신호_시차.xlsx": "stock/results/signal_lag.xlsx",
}


def relocated(data, src, dst):
    if src.suffix != ".md":
        return data
    def adjust(match):
        url = match[1]
        if re.match(r"(?:[a-zA-Z][\w+.-]*:|[/#])", url):
            return match[0]
        path, sep, anchor = url.partition("#")
        relative = Path(os.path.relpath(src.parent/path, dst.parent)).as_posix()
        return "](" + relative + sep + anchor + ")"
    return re.sub(r"\]\(([^()\s]+)\)", adjust, data.decode("utf8")).encode("utf8")


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def sync():
    STATE.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(STATE.read_text()) if STATE.exists() else {}
    current = dict(old)
    for name, original in FILES.items():
        src, dst = ROOT/original, REPORTS/name
        if not src.exists():
            print("원본 없음", original, flush=True)
            continue
        incoming = relocated(src.read_bytes(), src, dst)
        sha = lambda b: hashlib.sha256(b).hexdigest()
        a = sha(incoming)
        b = sha(dst.read_bytes()) if dst.exists() else None
        if a != b:
            if b is None or old.get(name) == b:
                replace(dst, incoming)
            elif old.get(name) == a:
                replace(src, relocated(dst.read_bytes(), dst, src))
                a = b
            else:
                print("양쪽 변경 충돌", name, flush=True)
                continue
        current[name] = a
    if current != old:
        replace(STATE,json.dumps(current).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true")
    watch = parser.parse_args().watch
    while True:
        try:
            sync()
            from embed_images import export
            for report in REPORTS.glob("[0-9][0-9]_*.md"):
                outputs = [report.with_suffix(ext) for ext in (".html", ".ipynb")]
                if any(not out.exists() or out.stat().st_mtime_ns < report.stat().st_mtime_ns for out in outputs):
                    export(report)
            sync()
        except OSError as exc:
            if not watch:
                raise
            print(exc, flush=True)
        if not watch:
            break
        time.sleep(3)
