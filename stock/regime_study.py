"""KOSPI 63거래일 장세 사례에서 기존 전략 실험을 독립적으로 반복한다."""
import re
import json
import argparse
import shutil
import subprocess
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

import signal_lag
import study
import trade_timing
import volume_events
from study_report import figures


def main(include_volume=False):
    source = Path("stock/results")
    out = source / "regimes"
    out.mkdir(exist_ok=True)
    calendar = pd.read_csv(source / "calendar.csv")
    days = pd.Index(calendar.loc[calendar.calendar, "day"])
    xml = Path(".tmp/study-kospi.xml")
    if xml.exists():
        prices = dict(re.findall(rb'<item data="(\d+)\|[^|]+\|[^|]+\|[^|]+\|([^|]+)\|', xml.read_bytes()))
        kospi = pd.Series([float(prices[d.replace("-", "").encode()]) for d in days[60:]], index=days[60:])
    else:
        kospi = pd.read_csv(out/"kospi.csv", index_col="day").close.loc[days[60:]]
    kospi.rename("close").to_csv(out / "kospi.csv", index_label="day")
    windows = kospi.rolling(63)
    returns = kospi / kospi.shift(62) - 1
    ranges = windows.max() / windows.min() - 1
    periods = {"전체": (kospi.index[0], kospi.index[-1])}
    for label, end in [("상승장", returns.idxmax()), ("하락장", returns.idxmin()), ("횡보장", ranges.idxmin())]:
        periods[label] = kospi.index[kospi.index.get_loc(end)-62], end
    combined = []
    ranking = []
    manifest = []
    lag_summaries = []
    node = Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe"
    for label, (begin,end) in periods.items():
        folder = out / label
        folder.mkdir(exist_ok=True)
        for module in (study, trade_timing, signal_lag):
            module.OUT = folder
        for file in ("universe.csv","inventory.csv"):
            shutil.copyfile(source / file,folder / file)
        calendar[calendar.day<=end].to_csv(folder/"calendar.csv",index=False)
        start = days.get_loc(begin)
        study.run(start)
        trade_timing.main(start)
        intermediate = Path(".tmp/signal_lag_regime.json")
        signal_lag.main(intermediate)
        sheet = json.loads(intermediate.read_text(encoding="utf8"))["체결 신호 종합"]
        lag_summaries.append(pd.DataFrame(sheet[1:],columns=sheet[0]).assign(구간=label))
        subprocess.run([node,"stock/signal_lag_workbook.mjs",intermediate,folder/"signal_lag.xlsx"],check=True)
        figures(folder)
        plt.close("all")
        result = pd.read_csv(folder/"strategy_results.csv")
        base = result.query("quarter=='ALL' and fee==0.0015").copy()
        combined.append(base.assign(regime=label))
        trades = pd.read_csv(folder/"trades.csv", dtype={"code":str}).query("fee==0.0015").copy()
        trades["profit"] = trades.proceeds-trades.basis
        profits = trades.groupby(["strategy","code"]).profit.sum().reset_index()
        profits["rank"] = profits.groupby("strategy").profit.rank(method="first",ascending=False)
        ranking.append(profits.assign(regime=label))
        period = kospi.loc[begin:end]
        assert base.days.eq(len(period)).all() and len(base)==6
        manifest.append([label,begin,end,len(period),period.iloc[-1]/period.iloc[0]-1,period.max()/period.min()-1])
        if label=="전체":
            pd.testing.assert_frame_equal(result,pd.read_csv(source/"strategy_results.csv"))
        if include_volume:
            volume_events.OUT = folder
            volume_events.main(begin,end)
    pd.concat(combined).to_csv(out/"comparison.csv", index=False, encoding="utf-8-sig")
    pd.concat(ranking).to_csv(out/"profit_by_code.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(manifest,columns=["regime","start","end","days","kospi_return","kospi_range"]).to_csv(out/"periods.csv",index=False,encoding="utf-8-sig")
    base = pd.concat(combined)
    sheets = {"구간":pd.DataFrame(manifest,columns=["구간","시작","종료","거래일","코스피등락률","고저폭률"]),
              "전략 성과":base[["regime","strategy","ret","mdd","trades","wins","losses","pnl","exposure"]].set_axis(
                  ["구간","전략","수익률","최대낙폭률","거래수","이익거래","손실거래","손익원","평균투입률"],axis=1),
              "체결 신호 전후":pd.concat(lag_summaries)}
    intermediate.write_text(json.dumps({k:[list(v),*json.loads(v.to_json(orient="values"))] for k,v in sheets.items()},
                                       ensure_ascii=False),encoding="utf8")
    subprocess.run([node,"stock/signal_lag_workbook.mjs",intermediate,out/"comparison.xlsx"],check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--volume", action="store_true", help="전 종목 거래량 사건 분석도 실행")
    main(parser.parse_args().volume)
