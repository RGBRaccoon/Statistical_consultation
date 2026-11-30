"""공통 4번. 저장소 루트에서 python stock/volume_events.py 로 실행한다."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "stock/results"
WINDOWS = [(-21, -1), (-11, -1), (-6, -1), (-1, 0), (0, 5), (0, 10), (0, 20)]
LABELS = ["전20", "전10", "전5", "당일", "후5", "후10", "후20"]


def baseline_ratio(volume):
    pos = np.flatnonzero(volume > 0)
    result = np.full(len(volume), np.nan)
    sums = np.r_[0., np.cumsum(volume[pos], dtype=float)]
    result[pos[20:]] = volume[pos[20:]] * 20 / (sums[20:-1] - sums[:-21])
    return result


def disjoint_events(events):
    kept = np.zeros_like(events)
    previous = -42
    for i in np.flatnonzero(events):
        if i - previous >= 42:
            kept[i] = True
            previous = i
    return kept


def window_returns(close):
    days = np.arange(len(close))
    observed = np.flatnonzero(close > 0)
    jumps = np.zeros(len(close), dtype=int)
    jumps[observed[1:]] = np.abs(close[observed[1:]] / close[observed[:-1]] - 1) > .5
    jumps = jumps.cumsum()
    raw, screened = [], []
    for start, end in WINDOWS:
        left, right = days + start, days + end
        valid = (left >= 0) & (right < len(close))
        ix = days[valid]
        values = np.full(len(close), np.nan)
        values[ix] = close[right[ix]] / close[left[ix]] - 1
        raw.append(values)
        clean = values.copy()
        clean[ix[jumps[right[ix]] != jumps[left[ix]]]] = np.nan
        screened.append(clean)
    return np.column_stack(raw), np.column_stack(screened)


def accumulate(target, returns, control, event):
    # 한 종목·분기·구간 안에서만 대조일 평균을 연결한다.
    available = np.isfinite(returns)
    n_control = (available & control[:, None]).sum(axis=0)
    n_event = (available & event[:, None]).sum(axis=0)
    usable = (n_control > 0) & (n_event > 0)
    control_sum = np.nansum(returns[control], axis=0)
    event_sum = np.nansum(returns[event], axis=0)
    target[usable, 0] += n_event[usable]
    target[usable, 1] += event_sum[usable]
    target[usable, 2] += control_sum[usable] / n_control[usable] * n_event[usable]


def main(begin=None, end=None, eligibility=None, calendar_path=None):
    cal = pd.read_csv(calendar_path or OUT / "calendar.csv")
    days = pd.Index(cal.loc[cal.calendar, "day"])
    active = np.ones(len(days), dtype=bool) if begin is None else (days >= begin) & (days <= end)
    history = days
    days = days[active]
    quarter = pd.to_datetime(days).to_period("Q").astype(str)
    quarters = quarter.unique()
    slices = [np.flatnonzero(quarter == q) for q in quarters]
    totals = np.zeros((3, 2, 2, len(quarters), len(WINDOWS), 3))
    files = sorted((ROOT / "stock_daily").glob("*.csv"))
    if not files:
        raise ValueError("입력 CSV 없음")
    rows = off_calendar = populated = 0
    for path in files:
        if eligibility is not None and path.stem not in eligibility:
            continue
        data = pd.read_csv(path, usecols=["거래일", "거래량", "종가"], index_col="거래일")
        rows += len(data)
        off_calendar += (~data.index.isin(days)).sum()
        data = data.reindex(history)
        ratio = baseline_ratio(data["거래량"].to_numpy(float))[active]
        if eligibility is not None:
            ratio[~days.isin(eligibility[path.stem])] = np.nan
        data = data.loc[days]
        populated += int(np.isfinite(ratio).any())
        close = data["종가"].to_numpy(float)
        close[close <= 0] = np.nan
        outcomes = window_returns(close)
        for j, threshold in enumerate((1.5, 2, 3)):
            event = ratio >= threshold
            controls = ratio < threshold
            for k, mask in enumerate((event, disjoint_events(event))):
                for q, ix in enumerate(slices):
                    if mask[ix].any() and controls[ix].any():
                        for s, returns in enumerate(outcomes):
                            accumulate(totals[j,k,s,q], returns[ix], controls[ix], mask[ix])
    records = []
    for j, threshold in enumerate((1.5, 2, 3)):
        for k, overlap in enumerate(("전체", "비중첩")):
            for s, screen in enumerate(("원시", "급변제외")):
                values = totals[j,k,s]
                for q, block in zip([*quarters, "전체"], [*values, values.sum(axis=0)]):
                    for label, (n, gross, ref) in zip(LABELS, block):
                        records.append(dict(기준배수=threshold, 중첩처리=overlap, 가격처리=screen,
                                            분기=q, 구간=label, 사건수=int(n),
                                            사건수익률_pct=100*gross/n if n else None,
                                            평시수익률_pct=100*ref/n if n else None,
                                            차이_pp=100*(gross-ref)/n if n else None))
    results = pd.DataFrame(records)
    results.to_csv(OUT / "volume_events.csv", index=False, encoding="utf-8-sig")
    fig, ax = plt.subplots(figsize=(8, 4))
    for threshold in (1.5, 2, 3):
        selection = results.query("기준배수 == @threshold and 중첩처리 == '전체' and 가격처리 == '급변제외' and 분기 == '전체'")
        ax.plot(range(7), selection["차이_pp"], marker="o", label=f"{threshold:g}x")
    ax.axhline(0, color="grey", linewidth=.8)
    ax.set_xticks(range(7), ["Prior 20", "Prior 10", "Prior 5", "Event day", "Next 5", "Next 10", "Next 20"])
    ax.set_ylabel("Return minus matched ordinary days (pp)")
    ax.set_title("Price returns around volume spikes")
    ax.legend(title="Volume threshold")
    fig.tight_layout()
    fig.savefig(OUT / "volume_events.png", dpi=160)
    plt.close(fig)
    print(json.dumps(dict(files=len(files), rows=rows, outside_calendar=int(off_calendar),
                          codes_with_baseline=populated, output_rows=len(results))))


if __name__ == "__main__":
    main()
