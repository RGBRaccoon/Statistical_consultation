"""거래 원장의 신호일을 복원해 조건값·체결·사후 방향을 연결한다."""
from pathlib import Path
import hashlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from study import ACTIONS, FIELDS, NAMES, OUT, rsi, signals


RULES = {
    "MA20": ("종가가 20일 평균 상향 교차", "종가가 20일 평균 하향 교차"),
    "RSI14": ("RSI가 30 상향 교차", "RSI가 70 하향 교차"),
    "Donchian": ("직전 20일 고가 최초 돌파", "직전 10일 저가 최초 이탈"),
    "Volume": ("20일 고가 최초 돌파 및 직전 20일 평균 거래량의 1.5배 이상", "직전 10일 저가 최초 이탈"),
    "Bollinger": ("전일 하단 미만에서 하단 이상·중심선 미만으로 복귀", "종가가 중심선 이상으로 진입 또는 지표 재개 시 중심선 이상"),
}


def main(start=60):
    cal = pd.read_csv(OUT / "calendar.csv")
    days = pd.DatetimeIndex(cal.loc[cal.calendar, "day"])
    trades = pd.read_csv(OUT / "trades.csv", dtype={"code": str}, parse_dates=["entry", "exit"])
    trades = trades[trades.fee.eq(.0015)]
    inventory = pd.read_csv(OUT / "inventory.csv", dtype={"code": str}).set_index("code")
    codes = pd.read_csv(OUT / "universe.csv", dtype={"code": str}).code
    records = []
    for code in codes:
        path = Path(".tmp/study-prices") / f"{code}.csv"
        if not path.exists():
            path = Path("stock_daily") / path.name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == inventory.at[code, "sha256"]
        f = pd.read_csv(path, names=["day", *FIELDS], header=0, parse_dates=["day"]).set_index("day").reindex(days)
        f = f.where((f.volume > 0) & (f.low > 0) & f.close.between(f.low, f.high))
        raw = f.close.copy()
        if code in ACTIONS:
            date, ratio = ACTIONS[code]
            f.loc[date:, ["close", "high", "low"]] *= ratio
            f.loc[date:, "volume"] /= ratio
        c = f.close
        ma = c.rolling(20).mean()
        info = pd.DataFrame(dict(close=c, ma20=ma, lower=ma-2*c.rolling(20).std(ddof=0),
                                 rsi14=rsi(c), high20=f.high.shift().rolling(20).max(),
                                 low10=f.low.shift().rolling(10).min(), volume=f.volume,
                                 prior_mean_volume=f.volume.shift().rolling(20).mean()))
        values = info.join(info.shift().add_prefix("prev_")).to_dict("records")
        flags = signals(f)
        for j, name in enumerate(NAMES):
            sig = flags[j] if name != "BH" else np.zeros(len(days))
            fills = {}
            for trade in trades[(trades.code == code) & (trades.strategy == name)].itertuples():
                entry, exit_day = days.get_loc(trade.entry), days.get_loc(trade.exit)
                if name != "BH":
                    assert sig[entry-1] == 1
                sell = np.flatnonzero(sig[entry:exit_day] == -1)
                forced = not len(sell)
                assert not forced or exit_day == len(days)-1
                fills[entry-1, 1] = (entry, "최초 매수" if name == "BH" else None, trade)
                fills[exit_day if forced else entry+sell[0], -1] = (exit_day, "평가 종료 청산" if forced else None, trade)
            events = {(t, int(sig[t])) for t in np.flatnonzero(np.isin(sig, [-1, 1])) if start-1 <= t < len(days)-1}
            for t, sign in sorted(events | fills.keys()):
                k, special, trade = fills.get((t, sign), (None, None, None))
                row = dict(strategy=name, code=code, side="매수" if sign==1 else "매도",
                           rule=special or RULES[name][int(sign==-1)], signal_day=None if special else days[t],
                           fill_day=None if k is None else days[k], fill_price=None if k is None else raw.iloc[k],
                           entry=None if not trade else trade.entry, exit=None if not trade else trade.exit,
                           roundtrip_net_pct=None if not trade else trade.ret*100)
                if not special:
                    row.update(values[t])
                for h in (1,5,20):
                    row[f"after_fill_{h}d_pct"] = (100*(c.iloc[k+h]/c.iloc[k]-1)
                                                    if k is not None and k+h<len(c) else np.nan)
                records.append(row)
        if code == codes.iloc[0]:
            chart_price = raw
    data = pd.DataFrame(records)
    assert data.fill_day.count() == 2*len(trades)
    data.to_csv(OUT / "timing_raw.csv", index=False, encoding="utf-8-sig")
    data["quarter"] = data.signal_day.fillna(data.fill_day).dt.to_period("Q").astype(str)
    groups = pd.concat([data, data.assign(quarter="ALL")])
    rows = []
    for key, g in groups.groupby(["quarter","strategy","side","rule"]):
        stats = dict(zip(["quarter","strategy","side","rule"],key))
        stats.update(signals=g.signal_day.count(), fills=g.fill_day.count())
        for h in (1,5,20):
            r = g[f"after_fill_{h}d_pct"].dropna()
            stats[f"valid_{h}d"] = len(r)
            stats[f"correct_{h}d_pct"] = 100*((r>0) if key[2]=="매수" else (r<0)).mean()
        rows.append(stats)
    pd.DataFrame(rows).to_csv(OUT / "timing_summary.csv", index=False, encoding="utf-8-sig")
    plt.rcParams["font.family"] = "Malgun Gothic"
    fig, axes = plt.subplots(6, 1, figsize=(14,12), sharex=True, sharey=True)
    for ax, name in zip(axes, NAMES):
        ax.plot(chart_price.iloc[start:], color="#8593a4", lw=1)
        for side, marker, color in [("매수","^","#076b53"), ("매도","v","#b2383a")]:
            g = data[(data.code==codes.iloc[0]) & (data.strategy==name) & (data.side==side)].dropna(subset=["fill_day"])
            ax.scatter(g.fill_day,g.fill_price,marker=marker,color=color,s=35,label=side,zorder=3)
        ax.set_ylabel(name)
    axes[0].legend(loc="upper left",ncol=2)
    fig.suptitle(f"{codes.iloc[0]} 삼성전자 · 종가(원)와 전략별 실제 매수·매도 체결일")
    fig.tight_layout()
    fig.savefig(OUT / "timing_fills.png", dpi=150)


if __name__ == "__main__":
    main()
