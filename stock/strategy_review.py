"""전체 전략 원장을 날짜 기준으로 정렬해 공통 질문의 근거 표를 생성한다."""

from collections import defaultdict
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

import study

ROOT = Path("stock/results")
RUN = ROOT / "all_strategies_20261214_075546"
OUT = ROOT / "strategy_review"
CAP = 2_000_000


def quarter_returns(equity, initial):
    ends = equity.groupby(equity.index.to_period("Q")).last()
    base = ends.shift()
    base.iloc[0] = initial
    return ends / base - 1


def sector_labels(days):
    rows = []
    with sqlite3.connect("file:stock_archive.sqlite3?mode=ro", uri=True) as db:
        for q, group in pd.Series(days, index=days).groupby(days.to_period("Q")):
            start = group.iloc[0]
            recent = pd.read_sql_query(
                """select day,code,json_extract(fields,'$.sector') sector
                from observations where day>=? and day<? and json_extract(fields,'$.sector') is not null
                and substr(json_extract(fields,'$.page_date'),1,10)=replace(day,'-','.')
                order by day,file""",
                db,
                params=[str((start - pd.Timedelta(days=10)).date()), str(start.date())],
            )
            if len(recent):
                rows.append(
                    recent.drop_duplicates("code", keep="last").assign(q=str(q))
                )
    labels = pd.concat(rows, ignore_index=True)
    return labels.loc[labels.sector.str.strip().ne("")]


def calculate():
    OUT.mkdir(exist_ok=True)
    assert (RUN / "COMPLETE").read_text().strip() == "3368"
    sums = defaultdict(lambda: 0)
    signal_stats = defaultdict(lambda: 0)
    lag = defaultdict(lambda: np.zeros(4))
    after_fill = defaultdict(lambda: np.zeros(4))
    ends, quarters, deals = [], [], []
    regimes = pd.read_csv(ROOT / "regimes/periods.csv").iloc[1:]
    fixed = set(pd.read_csv(ROOT / "universe.csv", dtype={"code": str}).code)
    comparisons = defaultdict(float)
    landscape = defaultdict(lambda: 0)
    for batch in sorted(RUN.glob("batch_*")):
        raw = pd.read_parquet(batch / "signals.parquet")
        px = raw.pivot(index="day", columns="code", values="close")
        days, codes = px.index, px.columns.tolist()
        price = px.to_numpy()
        adjusted = px.copy()
        for code, (date, ratio) in study.ACTIONS.items():
            if code in codes:
                adjusted.loc[date:, code] *= ratio
        forward = {
            h: (adjusted.shift(-h) / adjusted - 1).to_numpy() for h in [1, 5, 20]
        }
        history = np.lib.stride_tricks.sliding_window_view(
            adjusted.to_numpy(), 20, axis=0
        )
        for name in study.NAMES:
            a = pd.read_parquet(batch / f"{name}_daily.parquet")
            eq = a.assign(value=a.cash + a.position_value).pivot(
                index="day", columns="code", values="value"
            )
            assert eq.columns.tolist() == codes and eq.index.equals(days[60:])
            pos = a.groupby("day").position_value.sum()
            sums[name, "eq"] += eq.sum(axis=1)
            sums[name, "pos"] += pos
            ends.append(
                eq.iloc[-1].rename("equity").reset_index().assign(strategy=name)
            )
            qr = quarter_returns(eq, CAP)
            quarters.append(
                qr.rename_axis("q")
                .stack()
                .rename("ret")
                .reset_index()
                .assign(strategy=name)
            )
            trades = pd.read_parquet(batch / f"{name}_trades.parquet")
            if len(trades):
                deals.append(trades[["strategy", "ret", "basis", "proceeds"]])
            if name != "BH":
                sig = raw.pivot(index="day", columns="code", values=name).to_numpy(
                    dtype=float, na_value=np.nan
                )
                fills = a.pivot(index="day", columns="code", values="fill").to_numpy()
                for direction in [-1, 1]:
                    immediate = (fills == direction) & (sig[59:-1] == direction)
                    t, j = np.where(immediate)
                    t = t + 59
                    hist = history[t - 19, j, ::-1]
                    k = hist.argmin(axis=1) if direction == 1 else hist.argmax(axis=1)
                    lag[name, direction] += [
                        len(t),
                        k.sum(),
                        (hist[:, 0] / hist[np.arange(len(t)), k] - 1).sum(),
                        (sig[59:-1] == direction).sum(),
                    ]
                    ft, fj = np.where(fills == direction)
                    ft += 60
                    after = forward[5][ft, fj]
                    ok = np.isfinite(after)
                    after_fill[name, direction] += [
                        len(ft),
                        ok.sum(),
                        (direction * after[ok] > 0).sum(),
                        after[ok].sum(),
                    ]
                for h, future in forward.items():
                    for direction in [-1, 0, 1]:
                        mask = (sig == direction) & np.isfinite(future)
                        mask[:60] = False
                        signal_stats[name, h, direction] += np.column_stack(
                            (
                                mask.sum(1),
                                np.where(mask, future, 0).sum(1),
                                (mask & (future > 0)).sum(1),
                                (mask & (future < 0)).sum(1),
                            )
                        )
            else:
                sig = np.zeros_like(price)
            old = [j for j, c in enumerate(codes) if c in fixed]
            comparisons[name, "기존50 장기", 0.0015] += eq.iloc[-1, old].sum()
            comparisons[name, "전체 장기", 0.0015] += eq.iloc[-1].sum()
            for fee in (0.0, 0.003):
                daily, _ = study.simulate(
                    days, codes, price, sig, name, fee, capital_per_code=CAP
                )
                comparisons[name, "전체 장기", fee] += daily[-1][3]
            # 두 표본의 시작일·종료일·종목당 배정액을 일치시킨다.
            first = days.get_loc(pd.Timestamp("2024-06-26"))
            stop = days.get_loc(pd.Timestamp("2026-09-02")) + 1
            for label, idx in [
                ("전체 기존기간", list(range(len(codes)))),
                ("기존50 기존기간", old),
            ]:
                if idx:
                    daily, _ = study.simulate(
                        days[:stop],
                        [codes[j] for j in idx],
                        price[:stop, idx],
                        sig[:stop, idx],
                        name,
                        0.0015,
                        first,
                        CAP,
                    )
                    comparisons[name, label, 0.0015] += daily[-1][3]
            for r in regimes.itertuples():
                first = days.get_loc(pd.Timestamp(r.start))
                stop = days.get_loc(pd.Timestamp(r.end)) + 1
                daily, _ = study.simulate(
                    days[:stop],
                    codes,
                    price[:stop],
                    sig[:stop],
                    name,
                    0.0015,
                    first,
                    CAP,
                )
                landscape[name, r.regime] += np.array([[v[3], v[4]] for v in daily])
        print(batch.name, flush=True)
    capital = CAP * int((RUN / "COMPLETE").read_text())
    equity = pd.DataFrame({n: sums[n, "eq"] for n in study.NAMES})
    exposures = pd.DataFrame({n: sums[n, "pos"] / equity[n] for n in study.NAMES})
    equity.to_csv(OUT / "equity.csv")
    quarters_all = quarter_returns(equity, capital)
    quarters_all.to_csv(OUT / "quarters.csv")
    np.testing.assert_allclose((1 + quarters_all).prod(), equity.iloc[-1] / capital)
    e = pd.concat(ends).pivot(index="code", columns="strategy", values="equity")
    tr = pd.concat(deals).assign(pnl=lambda x: x.proceeds - x.basis)
    assert len(tr) == 482570 and len(e) == 3368
    annual = equity.groupby(equity.index.year).last()
    annual = annual / annual.shift().fillna(capital) - 1
    rows = []
    for name in study.NAMES:
        g = tr[tr.strategy == name]
        r = equity[name]
        diff = e[name] - e.BH
        ex = annual[name] - annual.BH
        omit = ex.idxmax()
        net = e[name] - CAP
        rows.append(
            [
                name,
                len(g),
                g.ret.gt(0).mean(),
                g.loc[g.ret > 0, "ret"].mean(),
                g.loc[g.ret < 0, "ret"].mean(),
                r.iloc[-1] - capital,
                r.iloc[-1] / capital - 1,
                1 - (r / r.cummax().clip(lower=capital)).min(),
                exposures[name].mean(),
                net.median(),
                net.gt(0).mean(),
                g.pnl.nlargest(int(np.ceil(len(g) * 0.01))).sum()
                / g.pnl.clip(lower=0).sum(),
                diff.idxmax(),
                (diff.sum() - diff.max()) / (capital - CAP),
                omit,
                (1 + annual[name].drop(omit)).prod()
                - (1 + annual.BH.drop(omit)).prod(),
                sums[name, "pos"].iloc[-1],
            ]
        )
    pd.DataFrame(
        rows,
        columns="strategy trades wins avgwin avgloss pnl ret mdd exposure median_pnl profitable top1 best_code omit_code best_year omit_year unliquidated".split(),
    ).to_csv(OUT / "overall.csv", index=False)
    rows = []
    for (name, h, d), data in signal_stats.items():
        if not d:
            continue
        control = signal_stats[name, h, 0]
        ok = (data[:, 0] > 0) & (control[:, 0] > 0)
        n = data[ok, 0].sum()
        s = data[ok].sum(0) / n
        c = np.average(control[ok] / control[ok, :1], weights=data[ok, 0], axis=0)
        i = 2 if d == 1 else 3
        rows.append([name, h, d, n, s[i], c[i], s[1], c[1]])
    pd.DataFrame(
        rows,
        columns="strategy days side n direction control_direction ret control_ret".split(),
    ).to_csv(OUT / "signals.csv", index=False)
    pd.DataFrame(
        [
            [n, d, a[0], a[1], a[2] / a[1], a[3] / a[1]]
            for (n, d), a in after_fill.items()
        ],
        columns="strategy side fills comparable direction5 ret5".split(),
    ).to_csv(OUT / "after_fill.csv", index=False)
    pd.DataFrame(
        [[n, d, a[3], a[0], a[1] / a[0], a[2] / a[0]] for (n, d), a in lag.items()],
        columns="strategy side signals immediate lag move".split(),
    ).to_csv(OUT / "timing.csv", index=False)
    rows = []
    for (n, regime), v in landscape.items():
        bh = landscape["BH", regime][:, 0]
        w = (v[:, 1] / v[:, 0]).mean()
        bh_weight = (landscape["BH", regime][:, 1] / bh).mean()
        bench = (w / bh_weight) * (bh[-1] / capital - 1)
        rows.append(
            [
                n,
                regime,
                len(bh),
                v[-1, 0] / capital - 1,
                w,
                bench,
                v[-1, 0] / capital - 1 - bench,
            ]
        )
    pd.DataFrame(
        rows, columns="strategy regime days ret exposure matched excess".split()
    ).to_csv(OUT / "regimes.csv", index=False)
    pd.DataFrame(
        [
            [n, s, f, v / (50 * CAP if s.startswith("기존50") else capital) - 1]
            for (n, s, f), v in comparisons.items()
        ],
        columns=["strategy", "sample", "fee", "ret"],
    ).to_csv(OUT / "comparisons.csv", index=False)
    labels = sector_labels(equity.index)
    qcodes = pd.concat(quarters, ignore_index=True)
    qcodes.q = qcodes.q.astype(str)
    panels = qcodes.merge(labels, on=["code", "q"], validate="many_to_one")
    sr = panels.pivot_table(index=["sector", "q"], columns="strategy", values="ret")
    sr["codes"] = panels.groupby(["sector", "q"]).code.nunique()
    sr.to_csv(OUT / "sectors.csv")
    panels[["q", "day", "sector", "code"]].drop_duplicates().to_csv(
        OUT / "sector_members.csv", index=False
    )


if __name__ == "__main__":
    calculate()
