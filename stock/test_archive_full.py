import hashlib
import io
import sqlite3
import json
from pathlib import Path
from types import SimpleNamespace
import zlib

import pytest

import archive_full
from archive_full import packed, receive, remote_run, setup


def test_process_workers_preserve_file_order_and_errors(tmp_path):
    from multiprocessing import get_context
    paths = [tmp_path / f"{code:06}.html" for code in range(40)]
    with get_context("spawn").Pool(2, initializer=archive_full.init_reader, initargs=(False,)) as pool:
        rows = list(pool.imap(archive_full.worker_record, paths, chunksize=16))
    assert [r["file"] for r in rows] == [p.name for p in paths]
    assert all("error" in r for r in rows)


def test_disconnect_before_first_day_preserves_ssh_status(monkeypatch):
    import subprocess
    import sys

    launch = subprocess.Popen

    def disconnected(command, **options):
        return launch([sys.executable, "-c", "raise SystemExit(255)"], **options)

    monkeypatch.setattr(archive_full.subprocess, "Popen", disconnected)
    db = sqlite3.connect(":memory:")
    setup(db)
    with pytest.raises(SystemExit, match="255"):
        archive_full.transfer("bigstat", "pass\n" * 20000, db)
    assert db.execute("select count(*) from days").fetchone() == (0,)


def test_interrupted_day_is_retried():
    db = sqlite3.connect(":memory:")
    setup(db)
    start = b'["begin","2025-08-08",1]\n'
    row = b'["row",{"file":"000050.html","error":"read"}]\n'
    with pytest.raises(ValueError):
        receive(io.BytesIO(start + row), db)
    assert db.execute("select count(*) from observations").fetchone()[0] == 0
    checksum = hashlib.sha256(row).hexdigest().encode()
    receive(io.BytesIO(start + row + b'["end","' + checksum + b'"]\n["done",1]\n'), db)
    assert db.execute("select n,failed from days").fetchone() == (1, 1)


def test_pilot_records_roundtrip_resume(tmp_path, monkeypatch):
    pilot = Path(__file__).with_name("results") / "pilot_000050.json"
    row = json.loads(pilot.read_text(encoding="utf8"))
    dates = ["2026-09-01", "2026-09-02"]
    for day in dates:
        folder = tmp_path / day
        folder.mkdir()
        (folder / row["file"]).touch()
    def fixture_reader(path, cache=None):
        return dict(row)
    monkeypatch.setattr(archive_full, "fast_read", fixture_reader)
    monkeypatch.setattr(archive_full, "examine", fixture_reader)
    def transfer(completed):
        stream = io.BytesIO()
        with monkeypatch.context() as context:
            context.setattr(archive_full.sys, "stdout", SimpleNamespace(buffer=stream))
            remote_run(tmp_path, completed, [(dates[1], row["file"], hashlib.sha256(packed(row)).hexdigest())])
        return stream.getvalue()
    original = transfer([])
    assert transfer([]) == original
    db = sqlite3.connect(":memory:")
    setup(db)
    # 첫 날짜 완료 뒤 연결 중단. 다음 실행에서 두 번째 날짜만 채운다.
    with pytest.raises(ValueError):
        receive(io.BytesIO(original[:original.index(b'["begin"', 1)]), db)
    receive(io.BytesIO(transfer([dates[0]])), db)
    assert db.execute("select count(*) from observations").fetchone() == (2,)
    assert db.execute("select count(*) from financial_changes").fetchone() == (1,)
    snapshots = db.execute("select compressed_json from snapshots").fetchall()
    assert [json.loads(zlib.decompress(s[0])) for s in snapshots] == [row["financials"]]
