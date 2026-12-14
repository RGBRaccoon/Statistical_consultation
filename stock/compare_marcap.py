"""기존 50종목의 거래비용 포함 성과를 marcap 일봉으로 재계산한다."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import shutil

import pandas as pd

import study

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "stock/results"


def main():
    calendar = pd.read_csv(RESULTS / "calendar.csv")
    days = calendar.loc[calendar.calendar, "day"]
    codes = pd.read_csv(RESULTS / "universe.csv", dtype={"code": str}).code
    columns = ["Date", "High", "Low", "Close", "Volume", "Amount", "Code"]
    prices = pd.concat([
        pd.read_parquet(ROOT / f"stock_history/raw/marcap/{year}.parquet",
                        columns=columns, filters=[("Code", "in", codes.tolist())])
        for year in (2024, 2025, 2026)
    ])
    prices.Date = pd.to_datetime(prices.Date).dt.strftime("%Y-%m-%d")
    prices = prices[prices.Date.isin(days)].copy()
    assert not prices.duplicated(["Code", "Date"]).any()
    assert set(prices.Code) == set(codes) and prices.Date.max() == days.iloc[-1]
    prices.Amount /= 1e6
    comparison = []
    baseline = pd.read_csv(RESULTS / "strategy_results.csv").query(
        "quarter == 'ALL' and fee == 0.0015").set_index("strategy")
    previous = Path.cwd()
    with TemporaryDirectory(dir=ROOT / ".tmp") as workspace:
        try:
            os.chdir(workspace)
            study.OUT.mkdir(parents=True)
            cache = Path(".tmp/study-prices")
            cache.mkdir(parents=True)
            for name in ("calendar.csv", "universe.csv"):
                shutil.copy(RESULTS / name, study.OUT / name)
            for code, group in prices.groupby("Code"):
                group.sort_values("Date")[columns[:-1]].to_csv(cache / f"{code}.csv", index=False)
            sessions, universe, px, signals = study.load()
            for i, name in enumerate(study.NAMES):
                daily, trades = study.simulate(sessions, universe, px, signals[min(i, 4)], name, .0015)
                equity = pd.Series([1e8] + [row[3] for row in daily])
                ret = equity.iloc[-1] / 1e8 - 1
                mdd = (1 - equity / equity.cummax()).max()
                comparison.append((name, baseline.loc[name, "ret"], ret,
                                   ret - baseline.loc[name, "ret"], mdd, len(trades)))
        finally:
            os.chdir(previous)
    out = pd.DataFrame(comparison, columns=["strategy", "original_return", "marcap_return",
                                            "difference", "marcap_mdd", "trades"])
    out.to_csv(RESULTS / "marcap_comparison.csv", index=False)
    print(len(prices), len(codes), days.iloc[60], days.iloc[-1])
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
