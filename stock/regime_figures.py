"""네 구간 보고서의 비교 그림을 결과표에서 다시 생성한다."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent / "results/regimes"
OUT = ROOT / "figures"
OUT.mkdir(exist_ok=True)
plt.rcParams.update({"font.family":"Malgun Gothic","axes.unicode_minus":False,
                     "axes.spines.top":False,"axes.spines.right":False,"font.size":11})
periods = pd.read_csv(ROOT/"periods.csv").set_index("regime")
stats = pd.read_csv(ROOT/"comparison.csv")
names = {"BH":"단순 보유","MA20":"이동평균","Donchian":"돈치안","Volume":"거래량 돌파","Bollinger":"볼린저","RSI14":"RSI 회복"}

def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT/name, dpi=170, bbox_inches="tight", facecolor="white")
    plt.close(fig)

# 전체 경로에서 세 구간이 차지하는 위치
idx = pd.read_csv(ROOT/"kospi.csv", parse_dates=["day"]).set_index("day").close
fig, ax = plt.subplots(figsize=(10,3.8))
ax.plot(idx.index,idx,color="#283745",lw=1.4)
for (label,row),color in zip(periods.iloc[1:].iterrows(),["#3c997e","#c96354","#9199ad"]):
    ax.axvspan(pd.Timestamp(row.start),pd.Timestamp(row.end),color=color,alpha=.28,label=label)
ax.set(title="같은 63거래일을 코스피 경로에서 비교한 위치",ylabel="코스피 종가 (포인트)")
ax.legend(frameon=False,ncol=3)
save(fig,"regime_windows.png")

# 동일 기간 순수익과 감수한 손실을 두 축으로 비교
fig,axes=plt.subplots(1,3,figsize=(12,4.6),sharey=True)
for ax,label in zip(axes,periods.index[1:]):
    sub=stats[stats.regime==label].set_index("strategy").loc[list(names)]
    y=np.arange(len(sub))
    ax.barh(y+.17,100*sub.ret,.32,color="#218071",label="순수익률")
    ax.barh(y-.17,-100*sub.mdd,.32,color="#bd7964",label="최대 낙폭 (음수 표시)")
    ax.axvline(0,color="#48545a",lw=.7)
    ax.set(yticks=y,yticklabels=list(names.values()),title=label,xlim=(-32,55),xlabel="%")
axes[0].invert_yaxis()
fig.legend(*axes[0].get_legend_handles_labels(),loc="upper center",ncol=2,frameon=False)
fig.subplots_adjust(top=.8)
fig.tight_layout(rect=(0,0,1,.91))
fig.savefig(OUT/"regime_risk_return.png",dpi=170,bbox_inches="tight")
plt.close(fig)

fig,axes=plt.subplots(1,2,figsize=(9,3.8))
bb=stats[stats.strategy=="Bollinger"].set_index("regime").loc[periods.index[1:]]
for ax,vals,title,unit in zip(axes,[bb.trades,100*bb.exposure],["실제 왕복 거래","평균 주식 투입률"],["회","%"]):
    bars=ax.bar(bb.index,vals,color="#75629a",width=.55)
    ax.bar_label(bars,fmt="%.1f" if unit=="%" else "%.0f",padding=3)
    ax.set(title=title,ylabel=unit,ylim=(0,max(vals)*1.2))
fig.suptitle("볼린저는 횡보장에서 한 번도 체결되지 않았다")
save(fig,"bollinger_activity.png")

lag=pd.read_excel(ROOT/"전체/signal_lag.xlsx",sheet_name="체결 신호 종합")
fig,axes=plt.subplots(1,2,figsize=(10,4.4),sharey=True)
for ax,side in zip(axes,["매수","매도"]):
    sub=lag[lag["방향"]==side].set_index("전략").loc[list(names)[1:]]
    y=np.arange(len(sub))
    ax.barh(y,-sub["기준점→신호평균일"],color="#537995")
    ax.barh(y,sub["도달평균일"],color="#c18b39")
    ax.axvline(0,color="black",lw=.8)
    ax.set(yticks=y,yticklabels=[names[k] for k in sub.index],title=side,xlim=(-16,6),
           xlabel="← 극값에서 신호까지   |   신호 후 첫 도달 → (거래일)")
axes[0].invert_yaxis()
fig.suptitle("신호일을 0으로 맞춘 실제 체결 신호의 평균 시차")
save(fig,"signal_clock.png")
