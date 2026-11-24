"""발표용 표본을 서버에서 읽고 표시값과 정규화된 값만 JSON으로 저장한다."""

import argparse
import inspect
import json
import re
import subprocess
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
from convert import number, table_records, txt


DAYS = ("2024-03-27", "2025-08-08", "2026-09-02")
CODES = ("000050", "005930", "105560", "069500")


def cap_value(display):
    value = re.sub(r"[\s,]", "", display)
    match = re.fullmatch(r"(?:(\d+)조)?(?:(\d+)억)?원", value)
    if match and any(match.groups()):
        return int(match[1] or 0) * 10000 + int(match[2] or 0)
    return None


def examine(path):
    raw = path.read_bytes()
    try:
        markup = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        markup = raw.decode("cp949")
    soup = BeautifulSoup(markup, "html.parser")
    code = txt(soup.select_one(".wrap_company .code"))
    if not code or path.stem.split("_")[-1] != code:
        raise ValueError("파일·페이지 코드 불일치")
    cap = soup.select_one("#_market_sum")
    display = txt(cap.find_parent("td")) if cap else ""
    sector = soup.select_one("h4 a[href*='type=upjong']")
    market = soup.select_one(".wrap_company img[alt]")
    pbr = soup.select_one("#_pbr")
    period = re.search(r"\d{4}\.\d{2}", txt(pbr.find_parent("tr").th)) if pbr else None
    financials = []
    table = next((t for t in soup.select("table") if txt(t.caption) == "기업실적분석 테이블"), None)
    if table:
        for _, row in table_records(table, txt(table.caption)):
            if row["metric"].startswith(("매출액", "영업이익", "ROE", "부채비율", "EPS", "BPS", "주당배당금", "시가배당률", "배당성향")):
                row["period"] = row["period"].replace("(E)", "")
                financials.append(row)
        if not financials:
            raise ValueError("기업실적표 구조 미인식")
        # 지표마다 표시 순서 전체를 직접 읽어 파서 출력과 대조한다.
        for tr in table.select("tbody tr"):
            metric = txt(tr.th)
            parsed = [r["value"] for r in financials if r["metric"] == metric]
            if parsed and parsed != [txt(cell).replace(",", "") for cell in tr.select("td")]:
                raise ValueError("표시값과 재무 열 불일치: " + metric)
    return dict(file=path.name, code=code, name=txt(soup.select_one(".wrap_company h2")),
                page_date=txt(soup.select_one("#time")), market=market.get("alt") if market else None,
                sector=txt(sector), sector_code=parse_qs(urlsplit(sector["href"]).query).get("no", [None])[0] if sector else None,
                cap_display=display, cap_100mn=cap_value(display), pbr=txt(pbr),
                bps_period=period[0] if period else None, financials=financials)


def pilot(root):
    days = sorted(p for p in root.iterdir() if p.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", p.name))
    selected = {p for p in days if p.name in DAYS}
    for i, day in enumerate(days):
        if day in selected and day.name in DAYS and i:
            selected.add(days[i - 1])
    report = {"missing_dates": sorted(set(DAYS) - {p.name for p in selected}), "dates": {}}
    for day in sorted(selected):
        files = sorted(day.glob("*.html"))
        picks = [p for p in files if p.stem.split("_")[-1] in CODES]
        legacy = next((p for p in files if "_" in p.stem), None)
        if legacy and legacy not in picks:
            picks.append(legacy)
        if not picks:
            picks = files[:1]
        rows = []
        for path in picks:
            try:
                rows.append(examine(path))
            except (OSError, ValueError, IndexError) as exc:
                rows.append(dict(file=path.name, error=str(exc)))
        report["dates"][day.name] = dict(file_count=len(files), samples=rows)
    # 한 종목의 인접 관측으로 E → 실적 전환을 찾는다. 양쪽 관측값을 남긴다.
    previous = None
    report["transitions"] = []
    for folder in days:
        if abs(date.fromisoformat(folder.name) - date(2025, 8, 8)) > timedelta(days=28):
            continue
        files = sorted(folder.glob("*005930.html"))
        if len(files) != 1:
            previous = None
            continue
        current = examine(files[0])
        profits = {r["period"]: r for r in current["financials"]
                   if r["metric"] == "영업이익" and "분기" in r["period_type"]}
        if previous:
            old_day, old = previous
            for key in profits.keys() & old.keys():
                if old[key]["estimate"] and not profits[key]["estimate"]:
                    report["transitions"].append(dict(code="005930", before=old_day, after=folder.name,
                                                      estimate=old[key], actual=profits[key]))
        previous = folder.name, profits
    return report


def remote_script():
    imports = (
        "import json, re\nfrom pathlib import Path\nfrom datetime import date, timedelta\n"
        "from urllib.parse import parse_qs, urlsplit\nfrom bs4 import BeautifulSoup\n"
    )
    definitions = (txt, number, table_records, cap_value, examine, pilot)
    return (imports + f"DAYS = {DAYS!r}\nCODES = {CODES!r}\n"
            + "\n".join(inspect.getsource(f) for f in definitions)
            + "\nprint(json.dumps(pilot(Path('/mnt/data/stock'))))\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sample", type=Path)
    source.add_argument("--ssh")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.sample:
        result = examine(args.sample)
    else:
        process = subprocess.run(["ssh", "-T", args.ssh, "python3 -"], input=remote_script().encode(),
                                 stdout=subprocess.PIPE, check=True)
        result = json.loads(process.stdout)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
