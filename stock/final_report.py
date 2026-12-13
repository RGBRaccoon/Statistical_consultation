from pathlib import Path
import re, json, base64
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

out=Path("stock/results/final")
reports=Path("reports")
d=pd.read_csv(out/"performance.csv")
q=pd.read_csv(out/"quarterly.csv")
keys=["era","cohort","end","strategy"]
reconstructed=q.assign(factor=1+q.ret).groupby(keys).factor.prod()-1
np.testing.assert_allclose(d.set_index(keys).ret.sort_index(),reconstructed.sort_index(),atol=1e-10)
base=pd.read_csv("stock/results/marcap_comparison.csv").set_index("strategy")
fixed=d.query("cohort=='기존50' and end=='2026-09-02'").set_index("strategy")
np.testing.assert_allclose(fixed.ret.sort_index(),base.marcap_return.sort_index())
names={"BH":"단순 보유","MA20":"이동평균","RSI14":"RSI 회복","Donchian":"돈치안 돌파","Bollinger":"볼린저 밴드","Volume":"거래량 확인형 돌파"}
plt.rcParams["font.family"]="Malgun Gothic"
plt.rcParams["axes.unicode_minus"]=False
fig,axes=plt.subplots(1,2,figsize=(12,5),sharey=True)
for ax,(end,g) in zip(axes,d.query("era==2019").groupby("end")):
    tab=g.pivot(index="cohort",columns="strategy",values="ret").reindex(["상위50","상위100","상위300"])*100
    for name,label in names.items():ax.plot([50,100,300],tab[name],marker="o",label=label)
    ax.axhline(0,color="gray",lw=.7); ax.set(xticks=[50,100,300],xlabel="준비기간 거래대금 상위 종목 수",title=end+" 종료")
axes[0].set_ylabel("비용 차감 누적 수익률 (%)")
fig.legend(*axes[0].get_legend_handles_labels(),loc="lower center",ncol=3)
fig.tight_layout(rect=(0,.13,1,1));fig.savefig(out/"period_comparison.png",dpi=150);plt.close(fig)
audit=[]
for path in sorted(reports.glob('0[1-5]_*.md')):
    heading='도입';section=[]
    def flush():
        if not section:return
        refs=re.findall(r'(?<!!)\[[^\]]*\]\(([^)]+)\)','\n'.join(section))
        for line in section:
            if line.startswith('|') and not re.match(r'\|[- :|]+$',line):
                kind='표의 행'
            elif line.startswith('!['):kind='그림'
            elif line.startswith('|') or not line.strip():continue
            else:kind='본문'
            own=re.findall(r'\[[^\]]*\]\(([^)]+)\)',line)
            sources=own or refs
            audit.append((path.name,heading,kind,line,' / '.join(dict.fromkeys(sources)), '근거 위치 연결' if sources else '별도 근거 확인 필요'))
        section.clear()
    for line in path.read_text(encoding="utf8").splitlines():
        if line.startswith('#'):flush();heading=line.strip('# ')
        else:section.append(line)
    flush()
audit=pd.DataFrame(audit,columns=['문서','절','종류','내용','원문 또는 절의 링크','점검 상태'])
raw=pd.read_csv('stock/results/timing_raw.csv')
hits=raw.query("strategy=='MA20' and side=='매수'")
assert (len(hits),hits.fill_day.count(),hits.after_fill_5d_pct.count(),(hits.after_fill_5d_pct>0).sum())==(1095,999,964,519)
with pd.ExcelWriter(reports/"최종_실험_근거.xlsx") as w:
    for frame,title in [(d,'전략성과'),(q,'분기별수익률'),(pd.read_csv(out/'members.csv',dtype={'code':str}),'표본'),(pd.read_csv(out/'rank_frequency.csv',dtype={'code':str}),'시총관측주기'),(pd.read_csv('stock/results/universe_expansion/ranked_universe.csv',dtype={'code':str}),'기존자료_적격순위'),(audit,'발표문_근거위치')]:
        frame.to_excel(w,sheet_name=title,index=False)
s="""# 기술지표대로 투자하면 정말 돈을 벌까?

## 왜 이 질문을 했나

투자자는 과거 가격과 거래량에서 매매 시점을 찾는다. 신호에 따라 사고팔았을 때 비용을 내고도 돈이 남는가? 같은 돈으로 같은 종목을 사서 보유했을 때보다 나은가? 이동평균·돌파 규칙은 미국 다우지수의 1897~1986년 자료에서도 검증된 연구 주제다. 여기서는 한국 개별 종목으로 시장과 기간을 바꾸고 결과가 표본 선택에 얼마나 의존하는지 살폈다. [Brock·Lakonishok·LeBaron 원문](https://doi.org/10.1111/j.1540-6261.1992.tb04681.x)

## 무엇을 어떻게 비교했나

각 실험은 1억원을 종목별로 똑같이 나누어 시작한다. 이동평균은 종가가 20일 평균을 위·아래로 통과할 때, RSI는 14일 지수가 30을 회복하거나 70 아래로 떨어질 때 사고판다. 돈치안은 직전 20일 최고가 돌파에 사고 10일 최저가 이탈에 판다. 볼린저는 하단 밴드 안으로 돌아올 때 사서 중심선에 닿으면 판다. 거래량 확인형은 돈치안 매수에 직전 20일 평균 거래량의 1.5배 조건을 더한다. 단순 보유는 최초 매수 후 종료일까지 보유한다. 매매 신호 확인 다음 시장일의 유효 종가로 체결하고, 매수·매도에 각각 0.15%를 적용한다. 배당과 현금 이자는 제외했다. 매수 미체결은 취소하고 매도는 유효 종가까지 기다린다. [전략별 공개 문헌과 세부 규칙](02_장세별_전략.md) · [체결 코드](../stock/study.py)

기존 발표는 2024년 표본 50개를 532시장일 동안 평가했다. 이번에는 2019년과 2024년 각각 첫 60시장일에 유효 거래가 50일 이상인 코드의 일평균 거래대금으로 순위를 고정했다. 각 시점에서 50·100·300종목을 뽑아 같은 규칙을 적용했다. 2019년 표본의 첫 평가일은 2019-04-02, 2024년은 2024-06-26이다. 발표 피드백의 ‘2025년 7월까지’는 그달 마지막 시장일인 7월 31일로 정했다. 두 종료일마다 계좌를 별도로 청산하므로 기간 단축의 효과를 비교할 수 있다. [연도별 원자료](https://github.com/FinanceData/marcap/tree/master/data) · [종목 목록·거래별 평균 손익·분기별 결과](최종_실험_근거.xlsx)

기존 일별 CSV 4,813개의 파일 해시를 대조해 921개 적격 코드와 기존 상위 50개 순위를 재현했다. marcap은 거래량·거래대금이 기존 수집값과 달라 2024년 상위 50개도 다시 구성된다. 표의 ‘기존50’은 발표 종목을 고정한 대조군이고 ‘상위50’은 marcap에서 선정한 표본이다. 동일 표본·동일 종료일에서 출처만 바꾸면 단순 보유는 +127.72%로 같았고 이동평균은 +73.41%에서 +78.84%로 바뀌었다. [동일 표본 재실험](12_기간_확대_수집_계획.md)

## 기간과 종목 수를 바꾸면 결론도 바뀌는가?

각 칸은 편도 비용 차감 후 누적 수익률(%)이다. 같은 행 안에서 전략을 비교한다. 서로 다른 길이의 행은 투자 기간 자체가 다르다.

"""
tab=d.pivot(index=['era','cohort','end'],columns='strategy',values='ret')
s+='|선정 연도|표본|종료일|'+'|'.join(names.values())+'|\n|---|---|---|'+'---:|'*6+'\n'
for (era,group,end),r in tab.iterrows():s+=f'|{era}|{group}|{end}|'+''.join(f'{100*r[k]:+.2f}|' for k in names)+'\n'
s+="""
![2019년 선정 표본에서 종료일과 표본 크기에 따른 전략 성과](../stock/results/final/period_comparison.png)

기존 50종목에서는 2025년 7월에 끝내도 단순 보유가 1위였다. 그러나 같은 시점부터 거래대금 상위 300개로 넓히면 그 종료일에는 RSI가 약 +10.4%, 단순 보유가 약 +4.6%였다. 2019년 선정 300개에서도 2025년 7월까지는 RSI가 앞섰고, 2026년 9월까지 보유하면 단순 보유가 앞섰다. 원래 결론은 표본과 종료일에 따라 달라진다. [수익률·MDD·기말 미청산 평가액](최종_실험_근거.xlsx)

## 신호가 맞는 것과 돈을 버는 것은 어떻게 다른가?

기존 발표의 이동평균 매수 조건 1,095건을 원장에서 다시 세었다. 999건이 체결됐고, 체결 종가와 5거래일 뒤 종가를 모두 확인한 964건 중 519건이 상승했다(53.8%). 별도로, 매수에서 매도까지 비용을 차감해 이익이 난 거래는 999건 중 394건이었다. 두 수치는 관찰 기간과 분모가 다르다. 볼린저의 완만한 자산 곡선도 매수 적중률 하나로 설명할 수 없다. 원래 실험에서 평균 주식 투입률은 11.4%였다. [조건별 매매 기록 해설](05_매매_타이밍.md) · [원장 산출 코드](../stock/trade_timing.py)

## 시장 순위를 왜 분기마다 보았나?

처음과 끝 사이에 어떤 기업이 상위권을 드나들었는지 한 표로 보여 달라는 발표 요구에 따라 분기를 택했다. 같은 종목 필터와 시가총액 정렬을 유지한 채 주기만 바꿔 확인했다. 각 기간의 마지막 유효 관측일을 사용해 월 31회에서 고유 기업 52곳, 분기 11회에서 50곳, 반기 6회에서 44곳을 관측했다. 월말 표에서 보인 에코프로와 HLB는 분기말 표에서 빠졌다. 분기는 11줄로 흐름을 설명하면서 두 기업의 일시 진입을 놓치는 요약이다. 맨 처음과 마지막 구간은 부분 기간이며 월중에만 일어난 진입도 남아 있을 수 있다. 기존 분기표 330칸의 이름과 순서를 전부 재현했다. [분기별 30개 기업 이름](01_1차_발표.md) · [관측일별 전체 명단](최종_실험_근거.xlsx)

## 기준값의 근거와 결과의 한계

- 시총 상위 30은 발표 과제의 관찰 대상이다. 거래대금 상위 50은 활발히 거래되는 표본을 고른 연구 설계이며 100·300개 결과가 그 선택의 민감도 검사다. 63시장일은 한 분기 정도 길이로 세 장세를 같은 길이로 맞춘 값이다. 상승·하락·횡보 사례는 지수 전체를 본 뒤 고른 구간이다. [장세 선정 방식과 원래의 손익·낙폭](02_장세별_전략.md)
- 신호 뒤 1·5·20일은 하루·약 한 주·약 한 달의 지속성을 비교하는 관측 창이다. 편도 0.15%는 공통 비용 가정이며 기존 실험에서는 0%·0.30%도 적용했다. 특정 설정을 여러 번 시험하고 가장 높은 결과를 택하면 성과를 과대평가할 수 있다. 이 보고서의 순위는 관측한 기간의 기술통계다. [비용별 결과](04_전략별_모의매매.md) · [Sullivan·Timmermann·White의 기술적 매매규칙 검증](https://doi.org/10.1111/0022-1082.00163)
- 장기 실험은 원시 시세에 기존 코드가 확인한 세 기업행동만 적용했다. 확대 표본 전체의 분할·합병·상장폐지 대금은 검증이 남아 있다. 마지막 날 팔 수 없는 보유분은 마지막 유효 가격으로 평가했다. 따라서 기말자산에는 실제 현금화할 수 있을지 확인되지 않은 금액이 들어갈 수 있다. 전략별 기말 잔액을 근거 파일에 함께 실었다. [계산 코드](../stock/final_study.py) · [원화 손익과 미청산 평가액](최종_실험_근거.xlsx)

## 결론

기술지표 매매로 돈을 번 경우가 있었고, 상승 구간이 길게 포함된 최종 종료일에는 모든 비교 표본에서 단순 보유가 가장 높은 누적 수익을 기록했다. 하지만 2025년 7월에 평가를 끝내면 확대 표본에서 순위가 뒤집혔고 손실을 낸 기술지표 전략도 있었다. 따라서 이번 자료로 말할 수 있는 범위는 ‘어느 기간, 어느 표본에서, 얼마를 벌고 어떤 낙폭을 감수했는가’까지다. 실전 초과수익이나 하락 예측력을 일반화하려면 기업행동·청산가를 검증하고 독립 기간에서 다시 평가해야 한다.

기존 발표의 시장·재무 아홉 문항, 장세별 손익과 개별 체결 사례는 각각의 보고서에서 볼 수 있다. 후속 아이디어는 별도의 실험 제안으로 보존했다. [시장과 기업 실적](01_1차_발표.md) · [장세별 분석](02_장세별_전략.md) · [후속 아이디어](03_후속_실험_계획.md) · [모의매매](04_전략별_모의매매.md) · [체결 타이밍](05_매매_타이밍.md)
"""
block = ["### 장기 300종목의 손익과 낙폭", "", "2019년 선정 표본을 2026년 9월까지 평가했다. 이익·손실 평균은 청산한 왕복 거래 기준이며, 순손익에는 기말 미청산 보유분의 평가액이 포함된다.", "", "|전략|청산 거래|이익 거래 평균|손실 거래 평균|순손익(원)|최대 낙폭|기말 미청산액(원)|","|---|---:|---:|---:|---:|---:|---:|"]
for v in d.query("era==2019 and cohort=='상위300' and end=='2026-09-02'").itertuples():
    block.append(f"|{names[v.strategy]}|{v.trades:,}|{100*v.avg_win:+.2f}%|{100*v.avg_loss:+.2f}%|{v.pnl:+,.0f}|{100*v.mdd:.2f}%|{v.ending_position:,.0f}|")
s=s.replace("## 신호가 맞는", "\n".join(block)+"\n\n## 신호가 맞는")
p=reports/'13_최종_보고서.md';p.write_text(s,encoding='utf8')
img=out/'period_comparison.png';nbtext=s.replace('../stock/results/final/period_comparison.png','attachment:period_comparison.png')
cell={'cell_type':'markdown','metadata':{},'source':nbtext.splitlines(True),'attachments':{img.name:{'image/png':base64.b64encode(img.read_bytes()).decode()}}}
p.with_suffix('.ipynb').write_text(json.dumps({'cells':[cell],'metadata':{},'nbformat':4,'nbformat_minor':4},ensure_ascii=False,indent=1),encoding='utf8')
