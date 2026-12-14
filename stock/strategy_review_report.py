"""검산된 집계 파일에서 한국어 통합 보고서와 오프라인 그림을 만든다."""

import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from strategy_review import OUT, ROOT

REPORTS = Path("reports")
sys.path.insert(0, str(REPORTS.resolve()))
from embed_images import export  # noqa: E402

LABEL = dict(
    MA20="이동평균",
    RSI14="RSI 회복",
    Donchian="돈치안 돌파",
    Bollinger="볼린저 밴드",
    Volume="거래량 확인형 돌파",
    BH="단순 보유",
)
ACTIVE = list(LABEL)[:-1]


def table(frame, digits=2):
    return frame.rename(index=LABEL, columns=LABEL).to_markdown(floatfmt=f".{digits}f")


def num(x):
    return f"{x:+.2f}"


def numbered_references(source):
    publications = {
        "https://ndlsearch.ndl.go.jp/en/books/R100000002-I000003143456": "Granville, J. E. (1960). A Strategy of Daily Stock Market Timing for Maximum Profit. 국립국회도서관 서지.",
        "https://doi.org/10.1111/j.1540-6261.1992.tb04681.x": "Brock, W., Lakonishok, J., & LeBaron, B. (1992). Simple Technical Trading Rules and the Stochastic Properties of Stock Returns. The Journal of Finance.",
        "https://cmtassociation.org/technically_speaking/technically-speaking-august-2006/": "CMT Association (2006). Technically Speaking, August 2006. J. Welles Wilder 인터뷰.",
        "https://www.globatc.com/wp-content/uploads/2025/01/Turtle-Rules.pdf": "Faith, C. The Original Turtle Trading Rules. System 1 진입 및 청산 규칙.",
        "https://www.bollingerbands.com/bollinger-band-rules": "Bollinger, J. Bollinger Band Rules. 개발자 공식 웹사이트.",
        "https://doi.org/10.1111/0022-1082.00280": "Lee, C. M. C., & Swaminathan, B. (2000). Price Momentum and Trading Volume. The Journal of Finance.",
        "https://www.sciencedirect.com/science/article/abs/pii/S0304405X0700195X": "Heston, S. L., & Sadka, R. (2008). Seasonality in the Cross-Section of Stock Returns. Journal of Financial Economics.",
        "https://www.sciencedirect.com/science/article/pii/S030440760100077X": "Sullivan, R., Timmermann, A., & White, H. (2001). Dangers of Data Mining: The Case of Calendar Effects in Stock Returns. Journal of Econometrics.",
        "https://www.nber.org/papers/w20439": "Daniel, K., & Moskowitz, T. J. (2014). Momentum Crashes. NBER Working Paper No. 20439.",
        "https://doi.org/10.1111/0022-1082.00146": "Moskowitz, T. J., & Grinblatt, M. (1999). Do Industries Explain Momentum? The Journal of Finance.",
    }
    entries = {}

    def cite(match):
        label, url = match.groups()
        if url not in entries:
            description = (
                publications[url]
                if url.startswith("https://")
                else f"프로젝트 자료. {label}. {Path(url).name}."
            )
            entries[url] = (len(entries) + 1, description)
        return f"[{entries[url][0]}]"

    # 재현 파일 목록은 직접 열 수 있게 두고 본문에서 인용한 자료만 번호를 부여한다.
    body, reproduction = source.split("## 근거와 재현", 1)
    body = re.sub(r"(?<!!)\[([^\]\n]+)\]\(([^)\s]+)\)", cite, body)
    references = [
        f"[{i}] {description} [자료 열기]({url})"
        for url, (i, description) in entries.items()
    ]
    return (
        body
        + "## 근거와 재현"
        + reproduction
        + "\n\n## 참고문헌\n\n"
        + "\n\n".join(references)
        + "\n"
    )


def build():
    def read(name, **kw):
        return pd.read_csv(OUT / (name + ".csv"), **kw)

    allr = read("overall", index_col="strategy", dtype={"best_code": str})
    eq = read("equity", index_col=0, parse_dates=True)
    quarter = read("quarters", index_col=0) * 100
    diff = quarter.sub(quarter.BH, axis=0).iloc[1:-1]
    signals = read("signals")
    timing = read("timing")
    regime = read("regimes")
    sector = read("sectors")
    sector = sector.loc[sector.codes >= 5].copy()
    comparisons = read("comparisons")
    members = read("sector_members", dtype={"code": str})
    sections = []

    def add(content):
        sections.append(content.strip())

    def figure(fig, name, alt):
        path = OUT / (name + ".png")
        fig.tight_layout()
        fig.savefig(path, dpi=135, bbox_inches="tight")
        plt.close(fig)
        add(f"![{alt}](../{path.as_posix()})")

    plt.rcParams.update({"font.family": "Malgun Gothic", "axes.unicode_minus": False})
    add("""# 기술지표로 매매하면 단순 보유보다 더 벌었는가?

국내 상장 종목 코드 3,368개의 신호·체결·계좌를 같은 기준으로 비교한 모의실험 | 2019년 4월 2일–2026년 12월 11일

## 질문과 답

기술지표를 따라 사고파는 전략은 비용을 내고도 돈을 벌었는가? 처음 50종목에서 본 결과가 기간과 종목을 늘려도 유지되는가? 이를 확인하기 위해 매수·매도 조건을 사전에 고정하고 각 종목에 같은 금액을 배정했다. 먼저 신호의 방향성을 확인하고, 그다음 체결 손익을 계산했다. 마지막으로 언제, 어느 업종에서 차이가 났으며 어떤 설명이 자료와 맞는지 살펴봤다.

**원장 평가 기준으로 다섯 전략 모두 누적 이익을 냈지만, 단순 보유를 앞선 전략은 RSI 회복 하나였다.** RSI는 +72.88%, 단순 보유는 +21.40%였다. RSI의 5일 뒤 매수 방향 적중률은 50.48%로 같은 날 무신호 종목(49.44%)보다 약 1%p 높았다. 높은 누적손익을 곧바로 높은 방향 예측률로 해석하기 어려운 이유다. 기말 미청산분과 기업행동의 영향은 아래 한계에 명시했다.

## 1. 어떤 전략을 어떻게 비교했나?

**다섯 가지 매매 규칙과 단순 보유(BH)에 같은 종목과 초기 자금을 주고 매매 시점만 각 규칙에 맡겼다. 따라서 이 실험이 답하는 것은 ‘같은 종목을 거래했을 때 사고파는 규칙을 추가할 가치가 있었는가’이다.**

거래대금 상위 50개로 시작한 기존 발표를 로컬 marcap에 수록된 모든 코드로 확대했다. 가격 이력이 있는 코드를 모은 표본으로, 보통주 외 종목과 중도 상장·거래 중단 종목을 포함한다. 종목별 초기 200만 원, 전략당 총 67억 3,600만 원이다. 늦게 거래를 시작한 코드의 자금도 처음부터 현금으로 대기한다. 종목 간 자금 이전, 배당, 현금 이자는 없다. 최초 60시장일은 지표 준비에 쓰고, 신호를 확인한 다음 시장일 종가로 체결한다. 편도 비용은 0.15%다.

이동평균은 종가가 20일 평균을 위·아래로 통과할 때 진입·청산한다. RSI 회복은 14일 RSI의 30 상향·70 하향 교차를 사용한다. 돈치안은 직전 20일 고가 돌파에 진입해 직전 10일 저가 이탈에 청산한다. 거래량 확인형은 같은 진입에 직전 20일 평균 거래량 1.5배 조건을 더한다. 볼린저는 하단 밴드 안으로 복귀하면 사고 중심선에 닿으면 판다. BH는 최초 매수 가능일에 사고 마지막 평가일까지 보유한다. 마지막 날 체결할 수 없으면 마지막 유효 가격으로 평가한다. [원래 규칙·공개 시점](04_전략별_모의매매.md)

### 전략 주석 · 무엇을 어디서 가져왔나?

- **이동평균.** 가격이 평균을 통과한 뒤 추세가 이어지는지 묻는다. 그랜빌의 1960년 저서는 역사적 배경이고, 이동평균과 가격 범위 돌파를 비교한 실증 연구도 있다. 이 보고서의 20일은 약 한 거래월의 추세를 보는 실험 설정이다. [Granville 저서 서지](https://ndlsearch.ndl.go.jp/en/books/R100000002-I000003143456) · [Brock·Lakonishok·LeBaron, 1992](https://doi.org/10.1111/j.1540-6261.1992.tb04681.x)
- **RSI 회복.** 와일더는 1978년 6월 RSI를 소개했다. 과매도에 들어가는 순간에 사면 하락이 이어지는 동안에도 매수하게 된다. 이번 실험은 반등의 시작을 확인한다는 가설에 맞춰 14일 RSI가 30을 다시 넘어설 때 사고 70 아래로 복귀할 때 판다. [와일더의 개발·발표 경위 인터뷰](https://cmtassociation.org/technically_speaking/technically-speaking-august-2006/)
- **돈치안 돌파.** 공개된 터틀 시스템 1의 직전 20일 돌파 진입·10일 반대쪽 돌파 청산을 참고했다. 원래는 장중 돌파와 직전 돌파 결과 등의 조건도 사용했다. 여기서는 일봉으로 모든 전략의 체결 시점을 맞추기 위해 종가 확인 후 다음 장 종가에 매매하고 매수 포지션만 운용한다. [Curtis Faith, The Original Turtle Trading Rules, 진입·청산 절](https://www.globatc.com/wp-content/uploads/2025/01/Turtle-Rules.pdf)
- **볼린저 밴드.** 개발자가 제시한 기본값은 20기간 평균과 표준편차 2배다. 밴드 접촉만으로 매매 방향을 정할 수 없다는 개발자의 설명을 고려해, 이번 실험에서는 하단 복귀를 진입 사건으로, 중심선 도달을 반등 목표로 명시했다. [John Bollinger, Bollinger Band Rules](https://www.bollingerbands.com/bollinger-band-rules)
- **거래량 확인형 돌파.** 가격 돌파가 같아도 참여가 활발할 때 결과가 달라지는지 확인하기 위해 돈치안에 조건 하나를 더했다. 거래량과 모멘텀의 관계에는 선행연구가 있고, 직전 20일 평균의 **1.5배**는 우리가 정한 비교값이다. [Lee·Swaminathan, 2000](https://doi.org/10.1111/0022-1082.00280)
- **단순 보유(BH).** 같은 종목에 같은 돈을 넣고 기다렸을 때 얻는 결과를 기준으로 삼았다. 이 비교가 있어야 시장 상승에 참여해 번 돈과 매매 시점을 선택해 추가로 번 돈을 구별할 수 있다. [실제 매매 규칙과 BH 구현](../stock/study.py)

> **설계 주석 · 왜 다음 날 종가와 공통 비용을 쓰나?** 오늘의 종가를 알아야 오늘의 신호를 계산할 수 있다. 다음 시장일 종가를 사용하면 신호를 만드는 데 쓴 가격에 이미 체결됐다고 가정하는 일을 피하고, 이전 발표와 체결 기준도 맞출 수 있다. 종목당 200만 원은 최초 1억 원을 50종목에 균등 배정한 기준을 유지한 값이다. 최초 60일은 지표의 과거 관측치를 마련하는 공통 준비 구간이다. 편도 0.15%는 수수료·세금의 실측치가 아니라 매매 횟수가 다른 전략에 같은 마찰을 부과하기 위한 가정이며, 아래에서 0%와 0.30%로도 계산했다. [기존 실험 설계](09_전략_실험_설계.md)

## 2. 비용을 내고 얼마를 벌었나?

**다섯 전략 모두 거래비용을 내고도 이익을 냈다. 그러나 같은 종목을 그대로 보유한 경우보다 더 번 것은 RSI 회복 하나였다. 초기 67억 3,600만 원에서 RSI는 약 49억 894만 원, BH는 약 14억 4,169만 원의 평가이익을 냈다. 나머지 네 전략에서 공통으로 얻은 이점은 수익 증가보다 작은 최대 낙폭이었다.**

누적수익률은 기말 평가액 기준이다. 최대 낙폭은 직전 자산 고점에서 가장 크게 줄어든 비율이다. 평균 이익과 평균 손실은 각각 이익·손실로 청산된 거래의 수익률이다.""")
    perf = allr[["trades", "avgwin", "avgloss", "pnl", "ret", "mdd", "exposure"]].copy()
    perf.iloc[:, [1, 2, 4, 5, 6]] *= 100
    perf.pnl /= 1e8
    perf.columns = [
        "청산 건수",
        "평균 이익(%)",
        "평균 손실(%)",
        "손익(억원)",
        "누적(%)",
        "낙폭(%)",
        "평균 주식 비중(%)",
    ]
    add(table(perf))
    fig, ax = plt.subplots(figsize=(10, 4))
    (eq / (3368 * 2e6) * 100).rename(columns=LABEL).plot(ax=ax)
    ax.set(xlabel="", ylabel="자산 지수 (시작 100)")
    figure(fig, "assets", "동일 초기자금에서 출발한 전략별 일별 평가자산")
    add(
        "### 처음 50종목의 결론은 어디서 달라졌나?\n\n동일 marcap 자료·종목당 자금·편도 비용에서 표본과 기간을 교차했다. 기존기간은 2024-06-26~2026-09-02, 장기는 전체 실험 기간이다. 각 구간 시작 때 새 계좌로 출발하며 이번 비교는 marcap의 전체 시장일을 썼다. 기존 발표와 자료원·거래일이 일부 다르다. 수치는 누적수익률(%)이다."
    )
    add(
        "> **설계 주석 · 왜 종목과 기간을 따로 바꾸나?** 발표 피드백은 종목 수와 기간을 모두 늘려 달라는 것이었다. 두 조건을 동시에 바꿔 순위가 달라지면 무엇이 차이를 만들었는지 구별하기 어렵다. 그래서 기간을 고정한 채 표본만 바꾼 비교와, 종목을 고정한 채 기간만 바꾼 비교를 함께 제시한다. [동일 조건 교차 실험 결과](../stock/results/strategy_review/comparisons.csv)"
    )
    comp = (
        comparisons.query("fee==0.0015")
        .pivot(index="strategy", columns="sample", values="ret")
        .reindex(LABEL)
    )
    add(
        table(
            comp[["기존50 기존기간", "전체 기존기간", "기존50 장기", "전체 장기"]] * 100
        )
    )
    add(
        "기존 기간에 종목만 늘려도 순위가 바뀌었다. 50종목에서는 BH +127.72%, RSI +36.34%였지만 전체 코드에서는 BH +16.46%, RSI +25.04%였다. 따라서 이번 역전에는 표본 확대만으로도 충분했다. ‘기존50 장기’는 2024년에 고른 종목을 과거로 추적한 사후 비교이므로 2019년에 실행 가능했던 선정 전략으로 해석할 수 없다."
    )
    fee = comparisons.query("sample=='전체 장기'").pivot(
        index="strategy", columns="fee", values="ret"
    )
    add(
        f"거래비용 민감도도 동일 기간에 다시 계산했다. 이동평균의 누적 수익률은 편도 비용 0%, 0.15%, 0.30%에서 각각 {', '.join(num(v * 100) + '%' for v in fee.loc['MA20'])}였다. 모든 전략의 비용별 결과는 [비교 원표](../stock/results/strategy_review/comparisons.csv)에 있다."
    )
    add(
        "## 3. 신호는 이미 움직인 뒤 떴는가? 이후 방향을 구별했는가?\n\n**추세를 따르는 규칙은 이미 움직인 가격을 확인하고 들어갔다. 돈치안 매수는 최근 저점에서 평균 20.33% 오른 뒤 발생했고, 5일 뒤 더 오른 비율은 43.99%로 같은 날 무신호 종목(45.19%)보다 낮았다. 반등을 노린 RSI와 볼린저만 5일 기준 매수 뒤 상승과 매도 뒤 하락이 모두 대조군보다 잦았다. 그 차이도 약 1~2%p여서 다음 주 방향을 뚜렷하게 가르는 신호라고 보기는 어렵다.**\n\n신호 직후 다음 날 같은 방향 체결이 확인된 경우의 평균이다. 직전 20거래일(신호일 포함) 최저·최고 종가가 여러 번 같으면 가장 최근 날짜를 썼다. 매도에는 지연 청산이나 마지막 날 강제 청산도 생기므로 다음 날 일치 건수와 전체 청산 건수는 다르다."
    )
    add(
        "> **설계 주석 · 왜 1·5·20일과 같은 날 무신호 종목을 보나?** 하루 뒤의 즉시 반응, 약 한 주 뒤의 지속성, 한 거래월 뒤의 지속성을 같은 신호에서 비교하기 위해 세 시점을 정했다. 시장 전체가 올랐던 날에 매수 신호가 몰리면 단순 적중률도 높아진다. 그래서 날짜별로 대조 종목을 고르고 신호 사건 수에 맞춰 가중했다. 신호일 이후 가격과 실제 체결 이후 가격은 출발일이 달라 별도로 집계한다. [집계 코드](../stock/strategy_review.py)"
    )
    tm = timing.copy()
    tm["방향"] = tm.side.map({1: "매수", -1: "매도"})
    tm["전략"] = tm.strategy.map(LABEL)
    tm["극값 대비(%)"] = tm.move * 100
    add(
        table(
            tm.set_index(["전략", "방향"])[
                ["signals", "immediate", "lag", "극값 대비(%)"]
            ].rename(
                columns={
                    "signals": "발생",
                    "immediate": "다음 날 체결 일치",
                    "lag": "극값 이후 거래일",
                }
            )
        )
    )
    add(
        "이동평균 매수는 저점에서 평균 9.47거래일, 돈치안 매수는 11.43거래일 뒤였다. 볼린저 매수는 평균 1.03거래일 뒤였다. 조건이 상승을 확인하는지, 하락 후 초기 복귀를 찾는지에 따라 시차가 달랐다. 볼린저의 중심선 매도는 목표가 도달이라는 목적도 있다."
    )
    add(
        "아래는 신호일과 1·5·20시장일 뒤의 종가가 모두 있는 사건을 사용한 비교다. 각 신호에 같은 날·같은 전략의 무신호 종목 평균을 붙여 비교일 구성을 맞췄다. 매수는 상승 확률, 매도는 하락 확률을 썼고 보합도 분모에 포함했다. 마지막 세 열은 신호 종목 평균수익률에서 대조군 평균수익률을 뺀 값(%p)이다. 매도 후 수익률 차이는 음수일수록 하락 가설에 부합한다."
    )
    sg = signals.assign(
        전략=signals.strategy.map(LABEL), 방향=signals.side.map({1: "매수", -1: "매도"})
    )
    k = sg.query("days==5").set_index(["전략", "방향"])
    tab = k[["n", "direction", "control_direction"]].copy()
    tab.iloc[:, 1:] *= 100
    tab.columns = ["5일 사건 수", "방향 확률(%)", "무신호(%)"]
    gap = sg.assign(gap=100 * (sg.ret - sg.control_ret)).pivot(
        index=["전략", "방향"], columns="days", values="gap"
    )
    add(table(tab.join(gap.rename(columns=lambda h: f"{h}일 차이"))))
    fills = read("after_fill")
    fills["방향"] = fills.side.map({1: "매수", -1: "매도"})
    fills["전략"] = fills.strategy.map(LABEL)
    ft = fills.set_index(["전략", "방향"])[
        ["fills", "comparable", "direction5", "ret5"]
    ].copy()
    ft.iloc[:, 2:] *= 100
    ft.columns = [
        "실제 체결",
        "5일 비교 가능",
        "5일 방향 일치(%)",
        "5일 평균 수익률(%)",
    ]
    add(
        "실제 체결 종가를 기준으로 다시 계산하면 다음과 같다. 마지막 날 강제 청산 등 이후 5시장일의 가격이 없는 체결은 마지막 두 열에서 빠진다."
    )
    add(table(ft))
    add(
        "신호의 적중률과 청산 승률은 분모와 측정 기간이 다르다. 이동평균은 5일 뒤 상승이 무신호보다 드물었고, 최종 청산 승률도 31.53%였다. 이익 거래의 평균 수익률이 손실 거래의 평균 손실 폭보다 커서 계좌 전체는 흑자였다. 반복 사건 간 의존성이 있어 위 차이는 기술통계로 해석한다."
    )
    add(
        "## 4. 어느 분기에 벌었으며, 같은 계절에 우위가 반복됐나?\n\n**절대수익과 상대성과의 답이 달랐다. 완전한 분기끼리 비교하면 2분기에는 다섯 전략 모두 수익률 중앙값이 양수였다. BH를 가장 일관되게 앞선 때는 3분기였다. 8번 중 6번 다섯 전략이 동시에 앞섰지만, 3분기 자체 수익률 중앙값은 다섯 중 네 전략에서 음수였다. 이 표본의 3분기 패턴은 ‘더 벌기 좋은 계절’보다는 ‘보유만 했을 때의 손실을 줄인 계절’에 가깝다.**\n\n계좌를 연속 운용해 전 분기 말과 이번 분기 말의 평가액을 비교했다. 첫·마지막 부분 분기도 자산 곡선에는 포함하고 계절 비교에서는 제외했다. 아래 그림에서 각 칸은 동일 분기 BH 대비 수익률 차이(%p)다."
    )
    fig, ax = plt.subplots(figsize=(13, 3.8))
    add(
        "> **설계 주석 · 왜 분기인가?** 처음 발표에서 요청한 것은 2년 반의 처음과 끝 사이에 어느 시기에 벌고 잃었는지 보여주는 것이었다. 분기는 같은 계좌의 성과를 한 해 네 구간으로 읽을 수 있는 집계 단위다. 이번에는 기간이 늘어 서로 다른 해의 같은 분기도 비교할 수 있게 됐다. 계좌는 연속 운용해 분기를 넘긴 포지션의 평가손익도 반영했다. 길이가 짧은 첫·끝 분기는 계절 비교에서 제외했다. Heston·Sadka가 연구한 단위는 같은 달이며, 이 보고서에서 분기를 선택한 근거는 발표 목적과 연속 비교 설계다. [Heston·Sadka의 월별 연구](https://www.sciencedirect.com/science/article/abs/pii/S0304405X0700195X) · [기존 분기별 결과](04_전략별_모의매매.md)"
    )
    values = quarter.sub(quarter.BH, axis=0)[ACTIVE].T
    v = np.percentile(np.abs(values), 90)
    im = ax.imshow(values, aspect="auto", cmap="RdBu", vmin=-v, vmax=v)
    ax.set_xticks(range(len(quarter)), quarter.index, rotation=90, fontsize=8)
    ax.set_yticks(range(5), [LABEL[n] for n in ACTIVE])
    fig.colorbar(im, ax=ax, label="BH 대비 %p (양끝 색 포화)")
    figure(fig, "quarters", "연도·분기별 단순 보유 대비 성과")
    rows = []
    for n in ACTIVE:
        for season, g in diff[n].groupby(diff.index.str[-1]):
            rows.append(
                [
                    LABEL[n],
                    season,
                    len(g),
                    int((g > 0).sum()),
                    g.median(),
                    g.drop(g.idxmax()).median(),
                ]
            )
    seas = pd.DataFrame(
        rows, columns=["전략", "분기", "횟수", "우위", "중앙값", "최고 해 제외"]
    )
    seas.to_csv(OUT / "seasonality.csv", index=False)
    add(
        table(
            seas.assign(
                요약=[f"{r.우위}/{r.횟수} · {r.중앙값:+.1f}" for r in seas.itertuples()]
            ).pivot(index="전략", columns="분기", values="요약")
        )
    )
    r = seas[seas.분기 == "3"]
    q3 = quarter.loc[diff.index[diff.index.str.endswith("3")]]
    add(
        f"3분기에 BH 자체는 {len(q3)}번 중 {q3.BH.lt(0).sum()}번 손실이었고 수익률 중앙값이 {q3.BH.median():+.2f}%였다. 다섯 전략이 동시에 앞선 분기는 {(q3[ACTIVE].sub(q3.BH, axis=0) > 0).all(axis=1).sum()}번이었다. 기술지표의 달력 효과와 주식 비중이 낮아서 약한 시장에서 덜 잃은 효과가 섞였을 가능성이 있다."
    )
    add(
        f"칸은 ‘BH를 앞선 해/관측한 해 · 차이 중앙값(%p)’이다. 3분기의 중앙값은 다섯 전략 모두 양수였다. 각 전략의 가장 좋았던 3분기를 한 번씩 제외해도 중앙값은 {r['최고 해 제외'].min():+.1f}~{r['최고 해 제외'].max():+.1f}%p였다. 같은 3분기 시장을 공유하므로 다섯 전략을 독립적인 반복으로 셀 수 없다. 계절성의 원인을 특정하거나 다음 3분기의 초과수익을 보장할 표본은 아니다. [월별 반복성을 연구한 Heston·Sadka](https://www.sciencedirect.com/science/article/abs/pii/S0304405X0700195X) · [달력 효과의 다중 탐색 문제](https://www.sciencedirect.com/science/article/pii/S030440760100077X)"
    )
    add(
        "## 5. 시장이 하락할 때의 차이는 현금 보유로 설명되는가?\n\n**현금 보유만으로 다섯 전략의 결과를 설명할 수 없었다. KOSPI 하락 사례에서 RSI는 +4.64%를 벌어 평균 주식 비중을 맞춘 대조군(+0.29%)을 4.35%p 앞섰고, 볼린저도 대조군을 3.40%p 앞섰다. 반면 나머지 세 전략은 각자의 대조군보다 낮았다. 현금 비중을 고려한 뒤에도 남은 차이는 이 구간의 종목별 보유 시점과 비용을 함께 반영하므로, 매도 타이밍만의 효과로 돌릴 수 없다.**\n\n기존 발표의 KOSPI 63시장일 사례를 그대로 사용했다. 상승은 2026-03-04~06-04, 하락은 2026-06-04~09-02, 횡보는 2024-08-06~11-11이다. 구간마다 전체 코드 계좌를 동일 현금으로 새로 시작했다. ‘하락장’은 KOSPI를 기준으로 붙인 이름이어서 전체 코드 단순 보유 수익률과 부호가 다를 수 있다."
    )
    rr = (
        regime.pivot(index="strategy", columns="regime", values="ret").reindex(LABEL)
        * 100
    )
    down = regime.query("regime=='하락장'").set_index("strategy")
    rr["하락장 비중대조"] = down.matched * 100
    rr["하락장 대조 대비(%p)"] = down.excess * 100
    add(table(rr))
    add(
        "비중 대조군은 BH와 무이자 현금을 혼합한 사후 설명용 기준이다. 구간 평균 실제 주식 비중의 비율(전략/BH)을 BH 누적수익률에 곱했다. 하락장에서 RSI와 볼린저는 같은 평균 비중 대조보다도 앞섰다. 남은 차이에는 종목 선택, 보유 시점, 거래비용이 함께 들어 있다. 상승 구간에서는 BH의 수익이 가장 컸다. 구간은 사후 선정한 한 사례씩이며 독립 반복 실험은 아니다. [급락 뒤 반등과 모멘텀을 연구한 Daniel·Moskowitz](https://www.nber.org/papers/w20439)"
    )
    add(
        "> **설계 주석 · 왜 63시장일마다 장세를 비교하나?** 한 분기 정도 길이로 보유 기회를 맞추기 위해 기존 발표에서 선택한 값이다. 당시 KOSPI의 63시장일 수익률이 최대·최소인 창과 고저 범위가 가장 좁은 창을 골랐다. 시작할 때 같은 현금을 주면 이전 장세에서 넘겨받은 포지션의 영향을 줄일 수 있다. 주식 비중을 맞춘 대조군은 손실을 덜 본 이유가 현금을 오래 들고 있었기 때문인지 점검하는 사후 비교다. [장세 선정 코드](../stock/regime_study.py)"
    )
    add("## 6. 같은 업종 안에서도 기술지표 전략이 유리했나?")
    add(
        "**업종을 맞춘 뒤에도 RSI의 우위는 여러 업종에 남았다. 비교 가능한 67개 업종 중 BH 대비 분기 수익률 차이의 중앙값이 양수인 업종은 RSI 47개, 볼린저 31개, 돈치안 17개, 거래량 확인형 16개, 이동평균 12개였다. RSI의 상대성과가 특정 업종 하나에서만 나온 결과일 가능성은 낮다. 다만 이 비교가 포괄하는 기간은 2024년 2분기~2026년 3분기다.**"
    )
    add(
        "> **설계 주석 · 왜 업종 안에서 비교하나?** 업종 전체가 오른 기간에는 그 업종을 보유한 전략도 함께 오를 수 있다. 같은 업종·같은 분기·같은 종목의 BH를 대조군으로 두어 이 영향을 줄였다. 분기 시작 전에 관측된 업종만 연결하고, 소수 종목이나 한두 분기가 순위를 결정하는 일을 줄이려고 최소 5개 코드·6개 분기라는 표시 기준을 정했다. 선행연구는 업종 모멘텀이라는 가설의 근거이며 이 최소 표본 수는 이번 분석의 선택이다. [Moskowitz·Grinblatt, 1999](https://doi.org/10.1111/0022-1082.00146)"
    )
    sec = sector.set_index(["sector", "q"])
    delta = sec[ACTIVE].sub(sec.BH, axis=0) * 100
    median = delta.groupby(level=0).median()
    median = median.loc[delta.groupby(level=0).size() >= 6]
    add(
        f"각 분기 시작 전 열흘 안에 아카이브에서 확인한 최신 업종을 적용했다. 연결 범위는 {members.q.min()}~{members.q.max()}, {members.code.nunique():,}코드·{members.sector.nunique()}업종이다. 이전 연도로 업종을 소급하지 않았다. 각 업종·분기에 같은 종목별 전략 계좌와 BH 계좌의 분기 수익률을 동일가중했다. 5개 코드 이상인 분기가 6회 이상인 {len(median)}개 업종만 순위를 비교했다. 아래는 업종 내 분기 차이 중앙값의 양끝이며, 여러 업종에서 최대·최소를 찾아낸 탐색 결과다."
    )
    rows = []
    for n in ACTIVE:
        line = []
        for industry in (median[n].idxmax(), median[n].idxmin()):
            g = delta.loc[industry, n]
            byyear = g.groupby(g.index.str[:4]).mean()
            line.extend(
                [industry, round(g.median(), 2), f"{sum(byyear > 0)}/{len(byyear)}"]
            )
        rows.append([LABEL[n], *line])
    add(
        table(
            pd.DataFrame(
                rows,
                columns=[
                    "전략",
                    "상단 업종",
                    "중앙값(%p)",
                    "우위 연도/관측",
                    "하단 업종",
                    "중앙값(%p) ",
                    "우위 연도/관측 ",
                ],
            ).set_index("전략")
        )
    )
    add(
        "연도 우위는 그해의 관측 분기 차이 평균이 양수인 경우다. 업종별 추세가 차이를 설명하는지도 점검했다. 직전 분기의 업종 일수익률 합의 절댓값을 일수익률 절댓값 합으로 나눈 값이 클수록 상승 또는 하락이 한 방향으로 이어진 업종이다. 직전 분기에 40일 이상 확인된 업종을 매 분기 중앙값 기준 상·하로 나눠 다음 분기의 BH 대비 차이 중앙값을 비교했다. [업종 수익률의 모멘텀을 분석한 Moskowitz·Grinblatt](https://doi.org/10.1111/0022-1082.00146)"
    )
    ds = pd.read_csv(
        ROOT / "first_presentation/sector_returns.csv", index_col=0, parse_dates=True
    )
    prior = []
    for q, g in ds.groupby(ds.index.to_period("Q")):
        efficiency = (g.sum().abs() / g.abs().sum()).where(g.count() >= 40).dropna()
        prior.extend(
            (s, str(q + 1), "지속 강" if x >= efficiency.median() else "지속 약")
            for s, x in efficiency.items()
        )
    trend = delta.reset_index().merge(
        pd.DataFrame(prior, columns=["sector", "q", "group"]), on=["sector", "q"]
    )
    trend = trend[trend.sector.isin(median.index)]
    trend.groupby("group")[ACTIVE].median().to_csv(OUT / "sector_trend.csv")
    effect = trend.groupby("group")[ACTIVE].median().T
    add(table(effect))
    fig, ax = plt.subplots(figsize=(8, 5))
    view = median.nlargest(6, "RSI14").sort_values("RSI14")
    im = ax.imshow(view, aspect="auto", cmap="RdBu", vmin=-10, vmax=10)
    ax.set_xticks(
        range(len(ACTIVE)), [LABEL[n] for n in ACTIVE], rotation=20, ha="right"
    )
    ax.set_yticks(range(len(view)), view.index)
    for y in range(len(view)):
        for x in range(len(ACTIVE)):
            val = view.iloc[y, x]
            ax.text(
                x,
                y,
                f"{val:+.1f}",
                ha="center",
                va="center",
                color="white" if abs(val) > 6 else "black",
            )
    ax.set_title("RSI의 BH 대비 차이 중앙값이 가장 높은 6개 업종")
    fig.colorbar(im, ax=ax, label="분기 수익률 차이 (%p)")
    figure(fig, "sector", "같은 업종 내 전략별 초과수익 차이")
    add(
        f"단위는 %p이며, 비교한 업종·분기는 {len(trend)}개다. 지속성이 강했던 집단의 중앙값이 더 높은 전략은 {int((effect['지속 강'] > effect['지속 약']).sum())}개였다. 과거 추세와 이후 전략 간의 연관성을 보는 비교다. 업종의 고유한 인과 효과를 추정한 결과로 읽기는 어렵다."
    )
    add(
        "## 7. 수익은 널리 발생했나, 몇 거래에 집중됐나?\n\n**전체 계좌가 벌었다고 해서 전형적인 종목도 번 것은 아니다. 가장 많이 번 RSI조차 흑자 계좌는 47.86%였고 종목별 손익 중앙값은 0원이었다. 청산 거래 상위 1%가 전체 이익 거래 금액의 35.39%를 차지했다. 이익은 큰 거래에 집중됐지만, BH 대비 가장 유리한 한 종목을 빼도 우위가 48.61%p, 가장 유리한 한 해를 빼도 19.60%p 남았다. 따라서 단 하나의 종목이나 연도가 순위를 결정했다고 보기도 어렵다.**\n\n모든 코드에 초기 200만 원을 배정했다. 종목 손익 중앙값과 흑자 코드 비율에는 거래하지 않고 현금만 유지한 계좌도 포함했다. 상위 1%는 모든 청산 거래 중 원화 이익이 가장 큰 1%가 전체 양의 거래 이익에서 차지하는 비중이다."
    )
    add(
        "> **설계 주석 · 왜 상위 1%와 최고 성과의 한 해를 따로 보나?** 큰 이익 몇 건만 있어도 합산 수익률은 높아질 수 있다. 원화 이익 상위 1%의 기여도와 종목별 손익 중앙값을 나란히 두면 전체 계좌와 전형적인 종목의 경험이 얼마나 다른지 알 수 있다. 가장 유리했던 종목·연도를 하나씩 제외한 값은 그 관측에 결론이 얼마나 의존하는지 보는 민감도 점검이다. [집계 코드](../stock/strategy_review.py)"
    )
    conc = allr[
        [
            "median_pnl",
            "profitable",
            "top1",
            "best_code",
            "omit_code",
            "best_year",
            "omit_year",
        ]
    ].copy()
    conc.median_pnl /= 10000
    for col in ["profitable", "top1", "omit_code", "omit_year"]:
        conc[col] *= 100
    conc.columns = [
        "중앙손익(만원)",
        "흑자 코드(%)",
        "상위1% 기여(%)",
        "제외 코드",
        "해당 코드 제외(%p)",
        "제외 연도",
        "해당 연도 제외(%p)",
    ]
    add(table(conc.loc[ACTIVE]))
    add(
        "제외 코드는 BH 대비 원화 차이가 가장 컸던 한 종목이다. 제외 연도는 포트폴리오 연간 수익률 차이가 가장 컸던 해이며, 나머지 연간 수익률을 각각 복리 연결했다. 시작·종료 연도는 부분 연도다. RSI는 흑자 코드가 절반 미만이고 종목 손익 중앙값도 0원이었지만, 가장 유리했던 한 종목 또는 한 해를 제외해도 BH보다 앞섰다. 계좌 평균 성과와 전형적인 한 종목의 경험은 달랐다."
    )
    add("""## 결론과 해석 범위

**기술지표로 사고팔면 더 벌 수 있는가? 이 표본에서는 RSI 회복에 대해서만 그렇다고 답할 수 있다.** 비용 차감 후 RSI는 +72.88%, 단순 보유는 +21.40%였고 최대 낙폭도 각각 16.52%, 37.85%였다. 처음 50종목에서 BH가 앞섰던 결론은 같은 기간에 종목만 확대해도 뒤집혔다. 따라서 처음의 순위를 전체 시장에 일반화할 수 없다.

**무엇이 차이를 만들었는가?** RSI 매수 신호의 5일 방향 우위는 약 1%p였으나, 실제 청산한 거래의 58.21%에서 이익이 났고 평균 이익(+30.62%)이 평균 손실의 크기(20.03%)를 웃돌았다. 즉 이 전략의 누적손익을 이해하려면 매수 직후의 방향보다 청산할 때까지 이익과 손실이 얼마나 쌓였는지를 봐야 한다. 이익이 여러 업종에 걸쳐 있었어도 한 종목 계좌의 손익 중앙값은 0원이었다. 결과가 지지하는 주장은 **같은 돈을 전체 코드에 나눠 운용한 계좌에서 RSI 규칙이 유리했다**는 범위까지다. 어떤 한 종목이나 다음 분기에도 그 이익이 반복될지는 이 실험으로 판정할 수 없다.

이 실험은 원시 시세에 기존 코드에서 확인한 세 기업행동만 보정했다. 나머지 분할·합병·코드 변경, 거래 중단 후 청산대금은 전수 확인되지 않았다. 마지막 유효 가격으로 남은 주식 평가액은 아래와 같다. 특히 큰 이익 거래의 기여도를 실제 매매 가능 수익으로 해석하기 전에 해당 종목 원시 시세와 기업행동 대조가 필요하다. 전체 코드에 사전에 동일 자금을 예약했으므로 이 결과는 실제 시가총액 가중 지수나 투자 가능한 보통주만의 성과와도 다르다.""")
    add(
        "기말 미청산 평가액은 "
        + ", ".join(
            f"{LABEL[n]} {allr.loc[n, 'unliquidated'] / 1e8:.2f}억 원" for n in LABEL
        )
        + "이다."
    )
    add("""## 근거와 재현

원장 53개 묶음의 482,570개 청산 거래를 합산했다. 분기 수익률을 복리 연결한 값과 전체 누적수익률이 일치하는지 계산 과정에서 검산했다. 같은 거래·종목·날짜를 공유하는 비교가 많아 표의 관측 수는 독립 표본 수와 다르다.

[실행 조건](../stock/results/all_strategies_20261214_075546/run.json) · [집계 코드](../stock/strategy_review.py) · [전체 손익](../stock/results/strategy_review/overall.csv) · [신호와 무신호 비교](../stock/results/strategy_review/signals.csv) · [신호 시차](../stock/results/strategy_review/timing.csv) · [분기 원표](../stock/results/strategy_review/quarters.csv) · [업종별 원표](../stock/results/strategy_review/sectors.csv) · [기존 장세 정의](../stock/results/regimes/periods.csv)

프로젝트 루트에서 `python stock/strategy_review.py`, 이어서 `python stock/strategy_review_report.py`를 실행하면 저장된 원장으로부터 표와 그림을 재생성할 수 있다.""")
    target = REPORTS / "14_전체_전략_통합분석.md"
    target.write_text(numbered_references("\n\n".join(sections)), encoding="utf8")
    export(target)


if __name__ == "__main__":
    build()
