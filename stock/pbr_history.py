"""시작일 저PBR 집단을 고정하고 분기별 상태와 재진입을 추적한다."""
from pathlib import Path
import sqlite3
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def draw(out):
    initial = pd.read_csv(out/"low_pbr.csv",dtype={"code":str}).set_index("code")
    dates = pd.read_csv(out/"quarterly_top30.csv")
    states = {}
    with sqlite3.connect("file:stock_archive.sqlite3?mode=ro",uri=True) as db:
        for quarter,day in dates[["분기","기준일"]].itertuples(index=False,name=None):
            values = pd.read_sql_query("""select code,json_extract(fields,'$.pbr') pbr from observations
              where day=? and substr(json_extract(fields,'$.page_date'),1,10)=replace(day,'-','.')
              and json_extract(fields,'$.sector_code') is not null
              and json_extract(fields,'$.market') in ('코스피','코스닥')""", db,params=(day,),index_col="code")
            pbr = pd.to_numeric(values.pbr.reindex(initial.index),errors="coerce")
            states[quarter] = np.select([pbr>=1,pbr>0],["1 이상","저PBR 유지"],"미확인")
    panel = pd.DataFrame(states,index=initial.index)
    assert panel.iloc[:,0].eq("저PBR 유지").all() and panel.iloc[:,-1].equals(initial.status)
    order = ["저PBR 유지","1 이상","미확인"]
    counts = panel.apply(pd.Series.value_counts).T.reindex(columns=order).fillna(0).astype(int)
    assert counts.sum(axis=1).eq(len(initial)).all()
    counts.insert(0,"기준일",dates["기준일"].tolist())
    counts.to_csv(out/"low_pbr_quarters.csv",encoding="utf-8-sig",index_label="분기")
    panel.to_csv(out/"low_pbr_paths.csv",encoding="utf-8-sig")
    with plt.rc_context({"font.family":"Malgun Gothic","axes.spines.top":False,"axes.spines.right":False}):
        fig,axes = plt.subplots(2,1,figsize=(9,5),sharex=True,layout="constrained")
        for ax,col,color in zip(axes,["저PBR 유지","1 이상"],["#207268","#9f522c"]):
            ax.plot(counts.index,counts[col],marker="o",color=color)
            ax.set_ylabel(col+" (곳)")
            ax.margins(y=.35)
            ax.set_ylim(bottom=max(0,ax.get_ylim()[0]))
            for i,v in enumerate(counts[col]):
                ax.annotate(str(v),(i,v),xytext=(0,6),textcoords="offset points",ha="center")
        axes[-1].tick_params(axis="x",rotation=30)
        fig.suptitle(f"처음 저PBR이었던 {len(initial)}곳의 분기별 상태")
        fig.savefig(out/"f5.png",dpi=160)
        plt.close(fig)
    print(counts)
    print("ever_ge_one",panel.eq("1 이상").any(axis=1).sum(),"ended_low_after_ge_one",
          (panel.eq("1 이상").any(axis=1)&panel.iloc[:,-1].eq("저PBR 유지")).sum())


if __name__=="__main__":
    draw(Path(__file__).resolve().parent/"results/first_presentation")
