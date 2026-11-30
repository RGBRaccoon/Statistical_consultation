"""재무 문항 3·4의 실측 분포와 분기별 부채 집단 경계를 그린다."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent/"results/first_presentation"


def draw(out=OUT):
    plt.rcParams.update({"font.family":"Malgun Gothic","axes.unicode_minus":False})
    e=pd.read_csv(out/"earnings_events.csv")
    # 음수 추정에서도 상회가 양수로 표시되도록 절댓값 분모를 적용한다.
    x=100*(e.actual-e.estimate)/e.estimate.abs().replace(0,np.nan)
    np.testing.assert_allclose(x,100*e.relative,equal_nan=True)
    e=e.assign(pct=x)
    groups=[("전체",e),*e.groupby("sector")]
    rows=[]
    for name,g in groups:
        v=g.pct.dropna()
        rows.append(dict(업종=name,전체건수=len(g),비율유효=len(v),하회=(g.actual<g.estimate).sum(),
                         일치=(g.actual==g.estimate).sum(),상회=(g.actual>g.estimate).sum(),
                         근접건수=v.abs().le(10).sum(),근접률=v.abs().le(10).mean(),
                         절대오차중앙값=v.abs().median(),중앙값=v.median()))
    stats=pd.DataFrame(rows).set_index("업종")
    stats.to_csv(out/"forecast_accuracy.csv",encoding="utf-8-sig")
    top=stats.drop("전체").query("비율유효>=30").nlargest(10,"절대오차중앙값")
    names=["전체",*top.index]
    # 양끝 열린 구간을 포함해 극단값도 각 행의 백분율에 들어간다.
    bins=["-100% 미만","-100~-50","-50~-10","±10% 이내","+10~+50","+50~+100","+100% 초과"]
    values=[]
    for name in names:
        v=(e if name=="전체" else e[e.sector==name]).pct.dropna()
        counts=np.array([(v<-100).sum(),((v>=-100)&(v< -50)).sum(),((v>=-50)&(v< -10)).sum(),
                         (v.abs()<=10).sum(),((v>10)&(v<=50)).sum(),((v>50)&(v<=100)).sum(),(v>100).sum()])
        assert counts.sum()==len(v)
        values.append(100*counts/len(v))
    fig,ax=plt.subplots(figsize=(10,6),layout="constrained")
    mat=np.array(values)
    ax.imshow(mat,cmap="Blues",norm=Normalize(0,mat.max()),aspect="auto")
    for (i,j),v in np.ndenumerate(mat):
        ax.text(j,i,f"{v:.1f}",ha="center",va="center",color="white" if v>mat.max()*.62 else "#12252c")
    ax.set_xticks(range(7),bins)
    ax.set_yticks(range(len(names)),[f"{n} ({stats.at[n,'비율유효']:,}건)" for n in names])
    ax.set_title("실제 영업이익은 예상을 얼마나 밑돌거나 웃돌았나?",pad=14)
    ax.set_xlabel("← 예상 하회                    추정 오차 구간 (%)                    예상 상회 →\n각 칸은 해당 업종 관측의 비중(%). 전체 및 절대오차 중앙값 상위 10개 업종(유효 30건 이상).")
    fig.savefig(out/"f3.png",dpi=160);plt.close(fig)

    panel=pd.read_csv(out/"quarterly_finance.csv")
    panel["tier"]=panel.groupby("quarter").debt.transform(lambda x:pd.qcut(x.rank(method="first"),3,labels=False))
    cuts=panel.groupby(["quarter","tier"]).debt.agg(["min","max","count"])
    cuts.to_csv(out/"debt_group_ranges.csv",encoding="utf-8-sig")
    v=panel.groupby("tier")[["crash0.1","ordinary0.1"]].mean()
    np.testing.assert_allclose(v,pd.read_csv(out/"debt_volatility.csv").iloc[:,1:3])
    fig,(ax,bt)=plt.subplots(1,2,figsize=(11.3,4.8),layout="constrained")
    v.set_axis(["하위 ⅓","중위 ⅓","상위 ⅓"]).set_axis(["시장 급락일","보통날"],axis=1).plot.bar(ax=ax,rot=0,color=["#38706a","#adb8c3"])
    ax.set(ylabel="다음 분기 일수익률 표준편차 (%)",title="부채비율 순위별 주가 변동성")
    ax.legend(frameon=False)
    for tier,label in [(0,"하위 집단 상한"),(1,"중위 집단 상한")]:
        y=cuts.xs(tier,level="tier")["max"]
        bt.plot(y.index,y.values,marker="o",label=label)
    bt.tick_params(axis="x",rotation=45)
    bt.set(title="실제 집단 경계는 분기마다 달라진다",ylabel="업종 부채비율 중앙값 (%)",xlabel="수익률 평가 분기 (분류에는 직전 분기말 자료 사용)")
    bt.legend(frameon=False)
    fig.suptitle("직전 분기말에 업종별 부채비율을 낮은 순서로 세 등분",fontsize=15)
    fig.savefig(out/"f4.png",dpi=160);plt.close(fig)


if __name__=="__main__":
    draw()
