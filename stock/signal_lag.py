"""기존 신호 원장과 같은 조정 종가로 최초 방향 도달일을 계산한다."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from study import ACTIONS, OUT, FIELDS


def main(output_path=Path(".tmp/signal_lag.json")):
    raw = pd.read_csv(OUT / "timing_raw.csv", dtype={"code": str})
    calendar = pd.read_csv(OUT / "calendar.csv")
    days = pd.Index(calendar.loc[calendar.calendar, "day"])
    records = []
    for code, group in raw.dropna(subset=["signal_day"]).groupby("code"):
        path = Path(".tmp/study-prices") / (code + ".csv")
        if not path.exists():
            path = Path("stock_daily") / path.name
        f = pd.read_csv(path, header=0, names=["day", *FIELDS]).set_index("day").reindex(days)
        close = f.close.where((f.volume > 0) & (f.low > 0) & f.close.between(f.low, f.high))
        if code in ACTIONS:
            start, ratio = ACTIONS[code]
            close.loc[start:] *= ratio
        prices = close.to_numpy()
        for r in group.itertuples():
            t = days.get_loc(r.signal_day)
            assert np.isclose(prices[t], r.close)
            status, lag, hit, price = "20일 미도달", None, None, None
            for h in range(1, 21):
                if t+h >= len(days) or not np.isfinite(prices[t+h]):
                    status = "관측 불완전"
                    break
                if (prices[t+h]-prices[t]) * (1 if r.side=="매수" else -1) > 0:
                    status, lag, hit, price = "도달", h, days[t+h], prices[t+h]
                    break
            window = prices[t-19:t+1]
            assert len(window) == 20 and np.isfinite(window).all()
            low = t - int(np.argmin(window[::-1]))
            high = t - int(np.argmax(window[::-1]))
            pivot = low if r.side == "매수" else high
            filled = pd.notna(r.fill_day)
            rebound = prices[t]/prices[low]-1 if r.strategy=="Bollinger" and r.side=="매도" else None
            records.append([r.signal_day, r.strategy, r.side, code, r.rule,
                            "20일 최저종가" if r.side=="매수" else "20일 최고종가",
                            days[pivot], prices[pivot], t-pivot, prices[t]/prices[pivot]-1, r.close,
                            r.fill_day if filled else None, days.get_loc(r.fill_day)-pivot if filled else None,
                            status, lag, hit, price, days[low] if rebound is not None else None, rebound])
    detail = pd.DataFrame(records, columns="신호일 전략 방향 종목코드 조건 사전기준 기준점일 기준점종가 기준점→신호일수 신호까지등락률 기준종가 체결일 기준점→체결일수 판정 거래일차 최초도달일 도달종가 볼린저반등기준일 저점대비반등률".split()).sort_values(["신호일","전략","방향","종목코드"])
    def summary(group):
        lag = group["거래일차"].dropna()
        missed = int((group["판정"]=="20일 미도달").sum())
        return [len(group), group["체결일"].count(),group["기준점→신호일수"].mean(),group["신호까지등락률"].mean(),
                group["기준점→체결일수"].mean(),group["저점대비반등률"].mean(), len(lag), missed, len(group)-len(lag)-missed,
                lag.mean(), lag.median(), int((lag==1).sum()), int((lag<=5).sum())]
    labels = "신호수 체결수 기준점→신호평균일 신호까지평균등락률 기준점→체결평균일 볼린저평균반등률 도달 미도달 불완전 도달평균일 도달중앙일 다음날도달 5일내도달".split()
    sheets = {}
    for title, keys in [("전략 종합",["전략","방향"]),("체결 신호 종합",["전략","방향"]),("날짜별 집계",["신호일","전략","방향"])]:
        subset = detail[detail["체결일"].notna()] if title.startswith("체결") else detail
        sheets[title] = pd.DataFrame([list(k)+summary(g) for k,g in subset.groupby(keys)],columns=keys+labels)
    sheets["날짜별 원장"] = detail
    sheets["해석 기준"] = pd.DataFrame([
        ["신호 전","신호일 포함 최근 20거래일 조정 종가의 최저점(매수)·최고점(매도). 동률은 가장 최근 날짜. 당일이면 0일."],
        ["해석 범위","기준점은 비교용 극값이다. 그날부터 가격이 연속 상승·하락했다거나 그날이 실제 추세 시작일이었다는 뜻은 아니다."],
        ["볼린저 매도","중심선 회복으로 매도하므로 최고점 대비 등락률과 20일 최저종가 대비 반등률을 함께 제시한다."],
        ["기준일","신호일의 기업행동 조정 종가. 최초로 이보다 높은 종가(매수) 또는 낮은 종가(매도)를 찾는다."],
        ["기간","다음 거래일부터 최대 20시장거래일. 가격이 같으면 계속 관찰한다."],
        ["결측","방향 도달 전에 가격이 빠지거나 평가기간이 끝나면 관측 불완전으로 구분한다."],
        ["평균·중앙값","20일 안에 도달한 신호만의 통계. 미도달·불완전은 별도 건수다."],
        ["범위","50종목. 날짜별 집계는 신호가 있는 날짜·전략·방향만 표시한다. 체결일 공란은 미체결이다."],
        ["해석","최초 방향 도달은 이후에도 그 방향이 유지됐는지 또는 거래비용을 회수했는지를 측정하지 않는다."],
        ["기계적 거래","BH 최초 매수·만기 청산과 능동 전략의 만기 청산은 방향 신호가 없어 제외했다."],
        ["출처","stock/results/timing_raw.csv, calendar.csv, stock_daily 종목별 시세 및 stock/study.py의 기업행동 조정."],
    ],columns=["항목","내용"])
    print(sheets["전략 종합"].to_string(index=False))
    output = {k:[list(v.columns),*json.loads(v.to_json(orient="values",force_ascii=False))] for k,v in sheets.items()}
    output_path.write_text(json.dumps(output,ensure_ascii=False),encoding="utf8")


if __name__ == "__main__":
    main()
