"""전체 marcap 기간과 종목의 독립 계좌를 묶음 단위로 기록한다."""
from pathlib import Path
import argparse
import json

import numpy as np
import pandas as pd

import study


def run(output):
    output.mkdir(parents=True, exist_ok=False)
    files = sorted(Path("stock_history/raw/marcap").glob("*.parquet"))
    columns = ["Date", "Code", "High", "Low", "Close", "Volume"]
    data = pd.concat([pd.read_parquet(f, columns=columns) for f in files], ignore_index=True)
    data.columns = ["day", "code", "high", "low", "close", "volume"]
    data.day = pd.to_datetime(data.day)
    assert not data.duplicated(["day", "code"]).any()
    days = pd.DatetimeIndex(sorted(data.day.unique()))
    groups = data.groupby("code", sort=True)
    codes = list(groups.indices)
    start, fee, capital = 60, .0015, 2_000_000
    meta = dict(files=[str(p) for p in files], inputs=len(data), codes=len(codes),
                first=str(days[0].date()), trading_start=str(days[start].date()),
                last=str(days[-1].date()), sessions=len(days), capital_per_code=capital,
                fee=fee, strategies=study.NAMES)
    (output/"run.json").write_text(json.dumps(meta, indent=2), encoding="utf8")
    print(meta, flush=True)
    for pos in range(0, len(codes), 64):
        batch = codes[pos:pos+64]
        prices, signals = [], []
        for code in batch:
            f = groups.get_group(code).set_index("day").reindex(days)
            f = f[["high", "low", "close", "volume"]].astype(float)
            f = f.where((f.volume > 0) & (f.low > 0) & f.close.between(f.low, f.high))
            prices.append(f.close.to_numpy().copy())
            if code in study.ACTIONS:
                date, ratio = study.ACTIONS[code]
                f.loc[date:, ["high", "low", "close"]] *= ratio
                f.loc[date:, "volume"] /= ratio
            signals.append(study.signals(f))
        px = np.stack(prices, axis=1)
        sig = np.stack(signals, axis=2)
        directory = output / f"batch_{pos:05d}.partial"
        directory.mkdir()
        index = pd.MultiIndex.from_product([days, batch], names=["day", "code"])
        observations = pd.DataFrame({"close": px.ravel()}, index=index)
        for i, name in enumerate(study.NAMES[:-1]):
            observations[name] = pd.array(sig[i].ravel(), dtype="Int8")
        observations.reset_index().to_parquet(directory/"signals.parquet", index=False)
        daily_index = pd.MultiIndex.from_product([days[start:], batch], names=index.names)
        for i, name in enumerate(study.NAMES):
            shape = (len(days)-start, len(batch))
            cash, exposure = np.empty(shape), np.empty(shape)
            qty, fill = np.empty(shape, dtype="int64"), np.zeros(shape, dtype="int8")

            def record(t, balances, shares, values, buys, sells):
                j = t-start
                cash[j], qty[j], exposure[j] = balances, shares, values
                fill[j, buys], fill[j, sells] = 1, -1

            totals, trades = study.simulate(days, batch, px, sig[min(i, 4)], name,
                                           fee, start, capital, observer=record)
            np.testing.assert_allclose((cash+exposure).sum(axis=1), [r[3] for r in totals])
            accounts = pd.DataFrame(dict(cash=cash.ravel(), shares=qty.ravel(),
                                         position_value=exposure.ravel(), fill=fill.ravel()),
                                    index=daily_index)
            accounts.reset_index().to_parquet(directory/f"{name}_daily.parquet", index=False)
            ledger = pd.DataFrame(trades, columns="strategy fee code entry exit exit_shares basis proceeds ret sessions".split())
            assert (fill == -1).sum() == len(ledger)
            ledger.to_parquet(directory/f"{name}_trades.parquet", index=False)
        directory.rename(directory.with_suffix(""))
        print(f"{pos+len(batch)}/{len(codes)}", flush=True)
    (output/"COMPLETE").write_text(str(len(codes)), encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
