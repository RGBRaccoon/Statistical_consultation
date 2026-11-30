"""전체 날짜를 원격에서 읽고 날짜 단위로 로컬 SQLite에 커밋한다."""

import argparse
import hashlib
import inspect
import json
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryFile
import zlib
from functools import lru_cache
from pathlib import Path

from archive_pilot import cap_value, examine, number, table_records, txt


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


@lru_cache(maxsize=512)
def financial_snapshot(fragment):
    from bs4 import BeautifulSoup

    table = BeautifulSoup(fragment, "html.parser").table
    cells = []
    for _, cell in table_records(table, txt(table.caption)):
        if cell["metric"].startswith(("매출액", "영업이익", "ROE", "부채비율", "EPS", "BPS", "주당배당금", "시가배당률", "배당성향")):
            cell["period"] = cell["period"].replace("(E)", "")
            cells.append(cell)
    if not cells:
        raise ValueError("재무표 구조 미인식")
    return cells


def fast_read(path, cache):
    from lxml import html
    from urllib.parse import parse_qs, urlsplit

    raw = path.read_bytes()
    try:
        source = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        source = raw.decode("cp949")
    doc = html.fromstring(source)

    def first_text(xpath):
        nodes = doc.xpath(xpath)
        if not nodes:
            return ""
        node = nodes[0]
        return node if isinstance(node, str) else " ".join(t.strip() for t in node.itertext() if t.strip())

    company = "//*[contains(concat(' ',normalize-space(@class),' '),' wrap_company ')]"
    code = first_text(company + "//*[@class='code']")
    if not code or code != path.stem.split("_")[-1]:
        raise ValueError("파일·페이지 코드 불일치")
    sector = "//h4//a[contains(@href,'type=upjong')]"
    cap = first_text("//*[@id='_market_sum']/ancestor::td[1]")
    period = re.search(r"\d{4}\.\d{2}", first_text("//*[@id='_pbr']/ancestor::tr[1]/th"))
    table = doc.xpath("//table[caption[normalize-space(.)='기업실적분석 테이블']]")
    cells = []
    if table:
        fragment = html.tostring(table[0], encoding="unicode", with_tail=False)
        digest = hashlib.sha256(fragment.encode()).digest()
        if code not in cache or cache[code][0] != digest:
            cache[code] = digest, financial_snapshot(fragment)
        cells = cache[code][1]
    return dict(file=path.name, code=code, name=first_text(company + "//h2"),
                page_date=first_text("//*[@id='time']"), market=first_text(company + "//img/@alt") or None,
                sector=first_text(sector), sector_code=parse_qs(urlsplit(first_text(sector + "/@href")).query).get("no", [None])[0],
                cap_display=cap, cap_100mn=cap_value(cap), pbr=first_text("//*[@id='_pbr']"),
                bps_period=period[0] if period else None, financials=cells)


def read_record(path, read, cache):
    try:
        return read(path, cache)
    except (OSError, ValueError, IndexError, AttributeError) as exc:
        return dict(file=path.name, error=str(exc))


def init_reader(fast):
    global worker_reader, worker_cache
    worker_reader = fast_read if fast else lambda path, cache: examine(path)
    worker_cache = {}


def worker_record(path):
    # 프로세스마다 캐시가 과도하게 커지는 것을 방지한다.
    if len(worker_cache) >= 512:
        worker_cache.clear()
    return read_record(path, worker_reader, worker_cache)


def remote_run(root, completed, checks, workers=1):
    from multiprocessing import get_context
    from contextlib import nullcontext
    import time
    try:
        import lxml.html
        read = fast_read
    except ImportError:
        read = lambda path, cache: examine(path)
    cache = {}
    for day, filename, reference in checks:
        row = read(root / day / filename, cache)
        if hashlib.sha256(packed(row)).hexdigest() != reference:
            # 표본과 고속 파서 결과가 다르면 검증된 표본 파서를 사용한다.
            read = lambda path, cache: examine(path)
            if hashlib.sha256(packed(read(root / day / filename, cache))).hexdigest() != reference:
                raise ValueError(f"원격 표본 변경: {day}/{filename}")
    folders = sorted(p for p in root.iterdir() if p.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", p.name))
    if not folders or not set(completed).issubset(p.name for p in folders):
        raise ValueError("날짜 폴더 목록 불일치")
    pool_context = (get_context("fork").Pool(workers, initializer=init_reader, initargs=(read is fast_read,))
                    if workers > 1 else nullcontext(None))
    print(f"원격 파서 {('lxml' if read is fast_read else 'BeautifulSoup')} · 작업자 {workers}개", file=sys.stderr, flush=True)
    with pool_context as pool:
        stream_days(folders, completed, pool, read, cache)


def stream_days(folders, completed, pool, read, cache):
    import time
    sent = set()
    for folder in folders:
        if folder.name in completed:
            continue
        files = sorted(folder.glob("*.html"))
        out = sys.stdout.buffer
        out.write(packed(["begin", folder.name, len(files)]) + b"\n")
        out.flush()
        checksum = hashlib.sha256()
        started = time.monotonic()
        rows = (pool.imap(worker_record, files, chunksize=16) if pool
                else (read_record(path, read, cache) for path in files))
        for row in rows:
            cells = row.pop("financials", None)
            if cells:
                key = hashlib.sha256(packed(cells)).hexdigest()
                row["snapshot"] = key
                if key not in sent:
                    out.write(packed(["snapshot", key, cells]) + b"\n")
                    sent.add(key)
            line = packed(["row", row]) + b"\n"
            checksum.update(line)
            out.write(line)
        out.write(packed(["end", checksum.hexdigest()]) + b"\n")
        out.flush()
        print(f"{folder.name} 처리 속도 {len(files)/max(time.monotonic()-started, 0.001):.1f}건/초", file=sys.stderr, flush=True)
    sys.stdout.buffer.write(packed(["done", len(folders)]) + b"\n")


def setup(db):
    db.execute("pragma foreign_keys=on")
    db.executescript("""
        create table if not exists days(day text primary key,n integer,partial integer,failed integer,sha256 text);
        create table if not exists snapshots(id text primary key, compressed_json blob);
        create table if not exists observations(day text,file text,code text,fields text,
            snapshot text references snapshots(id), primary key(day,file)) without rowid;
        create view if not exists financial_changes as
            select * from (select day,code,snapshot,lag(day) over w previous_day,
                lag(snapshot) over w previous_snapshot from observations where code is not null
                window w as (partition by code order by day,file))
            where previous_day is null or previous_snapshot is not snapshot;
    """)


class InterruptedTransfer(ValueError):
    pass


def receive(stream, db):
    day = None
    finished = False
    try:
        for line in stream:
            kind, *fields = json.loads(line)
            if kind == "begin" and day is None:
                day, expected = fields
                db.execute("begin immediate")
                count = partial = failed = 0
                checksum = hashlib.sha256()
                print(f"{day} 시작 · {expected:,}개", flush=True)
            elif kind == "snapshot" and day:
                key, cells = fields
                payload = packed(cells)
                if hashlib.sha256(payload).hexdigest() != key:
                    raise ValueError("재무표 해시 불일치")
                db.execute("insert or ignore into snapshots values (?,?)", (key, zlib.compress(payload)))
            elif kind == "row" and day:
                row, = fields
                checksum.update(line)
                count += 1
                failed += int("error" in row)
                if "error" not in row:
                    partial += int(not all(row.get(k) for k in ("sector_code","snapshot","pbr"))
                                   or row.get("cap_100mn") is None or day.replace("-", ".") not in row["page_date"])
                db.execute("insert into observations values (?,?,?,?,?)",
                           (day, row["file"], row.get("code"), packed(row).decode(), row.get("snapshot")))
            elif kind == "end" and day:
                if checksum.hexdigest() != fields[0] or count != expected:
                    raise ValueError(f"{day} 건수·해시 불일치")
                db.execute("insert into days values (?,?,?,?,?)", (day,count,partial,failed,fields[0]))
                db.commit()
                print(f"{day} 완료 · 정상 {count-partial-failed:,} 부분 {partial:,} 실패 {failed:,}", flush=True)
                day = None
            elif kind == "done" and day is None:
                finished = fields == [db.execute("select count(*) from days").fetchone()[0]]
            else:
                raise ValueError("전송 순서 오류")
        if not finished or day is not None:
            raise InterruptedTransfer("전송 중단. 같은 명령으로 재개하십시오.")
    finally:
        db.rollback()


def transfer(host, script, db):
    with TemporaryFile() as source:
        source.write(script.encode())
        source.seek(0)
        with subprocess.Popen(["ssh", "-T", host, "python3 -"], stdin=source, stdout=subprocess.PIPE) as proc:
            try:
                receive(proc.stdout, db)
                if proc.wait():
                    raise SystemExit(f"SSH 종료 코드 {proc.returncode}. 위 SSH 메시지를 확인하십시오.")
            except InterruptedTransfer as exc:
                raise SystemExit(f"SSH 종료 코드 {proc.wait()}. {exc}") from None
            finally:
                if proc.poll() is None:
                    proc.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ssh", default="bigstat")
    parser.add_argument("--workers", type=int, default=1, help="원격 서버의 병렬 파서 프로세스 수")
    parser.add_argument("--output", type=Path, default=Path("stock_archive.sqlite3"))
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers는 양수여야 합니다")
    pilot = json.loads(Path(__file__).with_name("results").joinpath("pilot_remote.json").read_text(encoding="utf8"))
    checks = [(day, row["file"], hashlib.sha256(packed(row)).hexdigest())
              for day, section in pilot["dates"].items() for row in section["samples"]]
    if pilot["missing_dates"] or not checks or not pilot["transitions"]:
        raise ValueError("원격 표본 확인 필요")
    with sqlite3.connect(args.output) as db:
        setup(db)
        complete = [r[0] for r in db.execute("select day from days")]
        functions = (txt, number, table_records, cap_value, examine, packed, financial_snapshot, fast_read,
                     read_record, init_reader, worker_record, stream_days, remote_run)
        script = ("import sys,re,json,hashlib\nfrom pathlib import Path\nfrom functools import lru_cache\n"
                  "from urllib.parse import parse_qs,urlsplit\nfrom bs4 import BeautifulSoup\n"
                  + "\n".join(inspect.getsource(f) for f in functions)
                  + f"\nremote_run(Path('/mnt/data/stock'),{set(complete)!r},{checks!r},{args.workers})\n")
        print(f"SSH 접속 시도 · 기존 저장 {len(complete)}일 · {args.output.resolve()}", flush=True)
        transfer(args.ssh, script, db)
        print("전 기간 전송 완료 · 날짜, 파일, 부분, 실패", db.execute(
            "select count(*),sum(n),sum(partial),sum(failed) from days").fetchone())


if __name__ == "__main__":
    main()
