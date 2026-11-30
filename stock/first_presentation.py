"""발표용 전 기간 1차 집계. 프로젝트 루트에서 실행한다."""
import json
import sqlite3
import zlib
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path("stock/results/first_presentation")
OUT.mkdir(exist_ok=True)
plt.rcParams.update({"font.family":"Malgun Gothic","axes.unicode_minus":False})
db = sqlite3.connect("file:stock_archive.sqlite3?mode=ro", uri=True)
def save(frame, name):
    frame.to_csv(OUT/(name+".csv"), encoding="utf-8-sig")
def plot(series, name, title, kind="bar", ylabel=""):
    ax = series.plot(kind=kind, figsize=(9,4), title=title, ylabel=ylabel)
    ax.figure.tight_layout()
    ax.figure.savefig(OUT/(name+".png"), dpi=150)
    plt.close(ax.figure)
def num(s):
    try: return float(str(s).replace(",",""))
    except ValueError: return np.nan

audit=pd.read_sql_query("""select d.*,count(o.file) stored,count(distinct o.code) codes,
sum(json_extract(fields,'$.cap_100mn') is null) cap_missing,
sum(json_extract(fields,'$.sector_code') is null) sector_missing,
sum(o.snapshot is null) financial_missing,
sum(substr(json_extract(fields,'$.page_date'),1,10)!=replace(d.day,'-','.')) stale
from days d left join observations o on o.day=d.day group by d.day order by d.day""",db)
assert (audit.n==audit.stored).all()
save(audit,"coverage")
market=pd.read_sql_query("""select day,code,json_extract(fields,'$.name') name,
json_extract(fields,'$.sector') sector,json_extract(fields,'$.cap_100mn') cap,
json_extract(fields,'$.pbr') pbr,snapshot from observations where
substr(json_extract(fields,'$.page_date'),1,10)=replace(day,'-','.')
and code glob '[0-9][0-9][0-9][0-9][0-9]0' and json_extract(fields,'$.sector_code') is not null
and json_extract(fields,'$.market') in ('코스피','코스닥')""",db)
market["pbr"]=pd.to_numeric(market.pbr,errors="coerce")
days=pd.Index(pd.read_csv("stock/results/kospi_sessions.csv").day)
market=market[market.day.isin(days)].copy()
from quarterly_top30 import quarterly_table
quarterly_table(market, OUT)
market["t"]=days.get_indexer(market.day)
price={}
for code in market.code.unique():
    path=Path("stock_daily")/(code+".csv")
    if path.exists():
        f=pd.read_csv(path,index_col="거래일",usecols=["거래일","종가"])
        price[code]=f["종가"].where(f["종가"]>0)
px=pd.DataFrame(price).reindex(days)
from study import ACTIONS
for code,(day,ratio) in ACTIONS.items():
    if code in px: px.loc[day:,code]*=ratio
ret=px.pct_change(fill_method=None)
def endpoints(first,last,label):
    pair=[]
    for day in (first,last):
        f=market[(market.day==day)&(market.cap>0)].sort_values(["cap","code"],ascending=[False,True]).set_index("code").copy()
        f["rank"]=np.arange(1,len(f)+1)
        pair.append(f)
    a,b=pair
    top=b.head(30)[["name","sector","cap","rank"]].join(a["rank"].rename("start_rank"))
    save(top,"top30_"+label)
    move=a[["rank","sector"]].join(b["rank"].rename("end_rank"),how="inner")
    move["move"]=move["rank"]-move.end_rank
    move["absolute"]=move.move.abs()
    save(move.groupby("sector")[["move","absolute"]].median(),"rank_move_"+label)
    return len(set(a.head(30).index)&set(b.head(30).index))
counts=market.dropna(subset=["cap"]).groupby("day").size()
a,b=counts.index[[0,-1]]
aa=counts.reindex(days[:20]).idxmax()
bb=counts.reindex(days[-20:][::-1]).idxmax()
rank=[endpoints(a,b,"raw"),endpoints(aa,bb,"coverage")]
plot(pd.Series(rank,index=["실제 양 끝","관측 충실일"]), "q1","시가총액 상위 30개 중 말기에 남은 종목 수")
p=market[["code","t","sector","cap"]].copy()
p["day"]=days.take((p.t+1).clip(upper=len(days)-1))
p=p[p.t<len(days)-1].merge(ret.stack().rename("ret").reset_index().set_axis(["day","code","ret"],axis=1),on=["day","code"])
p=p[p.cap>0].copy()
p["weighted"]=p.ret*p.cap
def sector_returns(df):
    g=df.groupby(["day","sector"])
    return (g.weighted.sum()/g.cap.sum()).unstack().reindex(days)
s=sector_returns(p)
eq=p.groupby(["day","sector"]).ret.mean().unstack().reindex(days)
mkt=(p.groupby("day").weighted.sum()/p.groupby("day").cap.sum()).reindex(days)
def monthly(s):
    return (1+s).groupby(s.index.str[:7]).prod(min_count=1)-1
disp=pd.DataFrame({"시총가중":monthly(s).std(axis=1),"동일가중":monthly(eq).std(axis=1),"사분위범위":monthly(s).quantile(.75,axis=1)-monthly(s).quantile(.25,axis=1)})
save(disp,"monthly_dispersion")
save(s,"sector_returns")
plot(disp*100,"q2","월별 업종 수익률 격차","line","%p")
cum=(1+s).prod(min_count=1)-1
save(pd.DataFrame({"누적수익률":cum,"관측일":s.count(),"제외시격차감소":{k:cum.std()-cum.drop(k).std() for k in cum.index}}),"sector_contribution")
def correlations(cut):
    spike=mkt.abs()>=mkt.abs().quantile(cut)
    out=[]
    for condition in [spike,(~spike)&mkt.notna()]:
        matrix=s[condition].corr(min_periods=10)
        out.append(matrix.where(np.triu(np.ones(matrix.shape),1).astype(bool)).stack())
    return pd.concat(out,axis=1,keys=["급변일","보통날"]).dropna()
corr=correlations(.9)
save(corr,"sector_pairs")
plot(corr.median(),"q3","같은 업종 쌍의 일수익률 상관 중앙값")
rolling={}
for w in [60,120]:
    rolling[w]=[s.iloc[i-w+1:i+1].corr(min_periods=2*w//3).where(np.triu(np.ones((s.shape[1],s.shape[1])),1).astype(bool)).stack().median() if i>=w-1 else np.nan for i in range(len(s))]
save(pd.DataFrame(rolling,index=days),"rolling_correlation")
# 분기 실적은 페이지에 표시된 결산월과 회계 기준을 보존한다.
financial={}
for key,blob in db.execute("select id,compressed_json from snapshots"):
    cells={}
    for r in json.loads(zlib.decompress(blob)):
        if "분기" in r["period_type"]:
            cells[(r["period"],r["basis"],r["estimate"],r["metric"])]=num(r["value"])
    financial[key]=cells
def newest(key):
    cells=financial.get(key,{})
    options=[(period,basis) for (period,basis,e,m),v in cells.items() if not e and m=="영업이익" and np.isfinite(v)]
    if not options:return [np.nan]*6
    period,basis=max(options)
    get=lambda m:cells.get((period,basis,False,m),np.nan)
    old=str(int(period[:4])-1)+period[4:]
    return [get("매출액"),get("영업이익"),get("영업이익률"),get("영업이익률")-cells.get((old,basis,False,"영업이익률"),np.nan),get("부채비율"),get("ROE(지배주주)")]
metrics=pd.DataFrame.from_dict({k:newest(k) for k in financial},orient="index",columns=["sales","profit","margin","improve","debt","roe"])
quarter=pd.PeriodIndex(days,freq="Q")
quarters=quarter.unique()
panels=[]
for q,nextq in zip(quarters,quarters[1:]):
    qdays=days[quarter==q]
    valid=counts.reindex(qdays).dropna()
    if valid.empty:continue
    day=valid.index[-1]
    f=market[market.day==day].join(metrics,on="snapshot")
    nd=days[quarter==nextq]
    sector_ret=(1+s.loc[nd]).prod(min_count=1)-1
    by=f[f.sales>0].groupby("sector")
    table=(by.profit.sum(min_count=1)/by.sales.sum(min_count=1)*100).rename("margin").to_frame()
    table["improve"]=by.improve.mean()
    table["equal_margin"]=by.margin.mean()
    table["return"]=sector_ret
    table["debt"]=f[f.debt>=0].groupby("sector").debt.median()
    table["vol"]=s.loc[nd].std()*100
    for threshold in [.1,.05]:
        crash=mkt<=mkt.quantile(threshold)
        table[f"crash{threshold}"]=s.loc[nd].loc[crash.loc[nd]].std()*100
        table[f"ordinary{threshold}"]=s.loc[nd].loc[~crash.loc[nd]].std()*100
    table["quarter"]=str(nextq)
    panels.append(table)
panel=pd.concat(panels).reset_index()
save(panel,"quarterly_finance")
relations=panel.groupby("quarter").apply(lambda g:g[["margin","improve","equal_margin","return"]].corr(method="spearman")["return"].drop("return"))
save(relations,"margin_correlations")
plot(relations.rename(columns={"margin":"이익률 수준","improve":"전년 대비 개선","equal_margin":"동일가중 수준"}),"f1","분기말 업종 이익률과 다음 분기 수익률의 순위상관","line")
panel["tier"]=panel.groupby("quarter").debt.transform(lambda x:pd.qcut(x.rank(method="first"),3,labels=False))
debt=panel.groupby("tier")[["crash0.1","ordinary0.1","crash0.05","ordinary0.05"]].mean()
save(debt,"debt_volatility")
plot(debt.iloc[:,:2].set_axis(["하위","중위","상위"]).set_axis(["급락일","보통날"],axis=1),"f4","부채비율별 다음 분기 업종 일수익률 표준편차","bar","%")
events=[]
for code,g in market.sort_values("t").groupby("code"):
    prev=None
    for row in g[["t","snapshot","sector"]].itertuples(index=False):
        if prev and row.t==prev.t+1 and row.snapshot!=prev.snapshot:
            old=financial.get(prev.snapshot,{})
            for (period,basis,e,m),actual in financial.get(row.snapshot,{}).items():
                if e or m!="영업이익" or not np.isfinite(actual):continue
                est=old.get((period,basis,True,m),np.nan)
                if not np.isfinite(est) or np.isfinite(old.get((period,basis,False,m),np.nan)):continue
                events.append([code,row.t,row.sector,period,basis,est,actual])
        prev=row
ev=pd.DataFrame(events,columns=["code","t","sector","period","basis","estimate","actual"]).drop_duplicates(["code","period","basis"])
ev["error"]=ev.actual-ev.estimate
ev["relative"]=ev.error/ev.estimate.abs().replace(0,np.nan)
ev["date"]=days.take(ev.t)
ev["direction"]=np.sign(ev.error)
save(ev,"earnings_events")
paths=[]
for e in ev.itertuples():
    if e.code not in ret or e.t<10 or e.t+10>=len(days):continue
    w=days[e.t-10:e.t+11]
    ar=ret.loc[w,e.code]-s.loc[w,e.sector]
    if ar.notna().all():paths.append([e.direction,*ar.cumsum()])
curves=pd.DataFrame(paths,columns=["direction",*range(-10,11)]).groupby("direction").mean().T
save(curves,"earnings_response")
plot(curves.rename(columns={-1:"하회",0:"일치",1:"상회"})*100,"f2","실적 첫 관측 전후 업종 차감 누적수익률","line","%p")
errors=ev.groupby("sector").agg(n=("error","size"),median_error=("error","median"),relative=("relative","median"),miss=("direction",lambda x:(x<0).mean()))
save(errors,"forecast_errors")
plot(errors.nlargest(10,"n").miss.sort_values()*100,"f3","사건 수 상위 10개 업종의 실적 하회 비율","barh","")
def lowpbr(first,last):
    f=market[(market.day==first)&(market.pbr>0)&(market.pbr<1)].join(metrics,on="snapshot").set_index("code")
    end=market[market.day==last].set_index("code")
    f["end_pbr"]=end.pbr
    f["status"]=np.select([f.end_pbr>=1,f.end_pbr>0],["1 이상","저PBR 유지"],"미확인")
    f["ret"]=px.loc[last]/px.loc[first]-1
    f["roe_group"]=np.select([f.roe>0,f.roe<0,f.roe==0],["양수","음수","0"],"미확인")
    return f
lp=lowpbr(a,b)
save(lp[["name","sector","pbr","roe","roe_group","end_pbr","status","ret"]],"low_pbr")
plot(lp.status.value_counts(),"f5","초기 저PBR 종목의 말기 상태")
print("rank",a,b,aa,bb,rank,"counts",len(market),market.code.nunique(),"disp",disp.iloc[[0,-1],0].tolist(),"corr",corr.median().to_dict(),"margin",relations.median().to_dict(),"events",len(ev),len(paths),"debt",debt.to_dict(),"pbr",lp.status.value_counts().to_dict(),lp.groupby("roe_group").ret.median().to_dict(),flush=True)

# 사건별 과거 관측만 사용하여 분기 전망 수정 경로를 복원한다.
histories={k:g.set_index("t").sort_index() for k,g in market[["code","t","snapshot"]].groupby("code")}
revisions=[]
responses=[]
for e in ev.itertuples():
    history=histories[e.code]
    record=[e.code,e.date,e.sector,e.actual,e.estimate]
    for month in [3,2,1]:
        cutoff=pd.Timestamp(e.date)-pd.DateOffset(months=month)
        t=days.searchsorted(cutoff.strftime("%Y-%m-%d"),side="right")-1
        i=history.index.searchsorted(t,side="right")-1
        snapshot=history.snapshot.iloc[i] if i>=0 else None
        record.append(financial.get(snapshot,{}).get((e.period,e.basis,True,"영업이익"),np.nan))
    revisions.append(record)
    if e.code not in ret or e.t<10 or e.t+10>=len(days):continue
    w=days[e.t-10:e.t+11]
    for benchmark,bench in [("업종",s.loc[w,e.sector]),("시장",mkt.loc[w])]:
        ar=ret.loc[w,e.code]-bench
        if ar.notna().all():responses.append([benchmark,e.date,e.direction,*ar.to_list()])
save(pd.DataFrame(revisions,columns=["code","date","sector","actual","last_est","E_3m","E_2m","E_1m"]),"forecast_revisions")
daily=pd.DataFrame(responses,columns=["benchmark","date","direction",*range(-10,11)])
rng=np.random.default_rng(20261130)
intervals=[]
for (benchmark,direction),g in daily.groupby(["benchmark","direction"]):
    grouped=g.groupby("date")
    total=grouped[list(range(-10,11))].sum().to_numpy()
    n=grouped.size().to_numpy()
    ix=rng.integers(len(n),size=(500,len(n)))
    boot=total[ix].sum(axis=1)/n[ix].sum(axis=1)[:,None]
    for span in (3,5):
        for offset in range(11-span):
            changes=boot[:,11+offset:11+offset+span].sum(axis=1)
            lo,hi=np.quantile(changes,[.025,.975])
            intervals.append([benchmark,direction,span,offset,len(g),len(n),lo,hi,lo<=0<=hi])
save(pd.DataFrame(intervals,columns=["benchmark","direction","span","day","events","dates","lo","hi","includes_zero"]),"response_intervals")
within=[]
cross=[]
for q,nq in zip(quarters,quarters[1:]):
    valid=counts.reindex(days[quarter==q]).dropna()
    if valid.empty:continue
    day=valid.index[-1]
    end=days[quarter==nq][-1]
    f=market[market.day==day].join(metrics,on="snapshot").set_index("code")
    f["ret"]=px.loc[end]/px.loc[day]-1
    f=f[f.sales>0]
    for sector,g in f.groupby("sector"):
        h=g[["margin","ret"]].dropna()
        if len(h)>=3 and h.nunique().min()>1:
            within.append([str(nq),sector,len(h),h.corr(method="spearman").iloc[0,1]])
    g=panel[panel.quarter==str(nq)].dropna(subset=["margin","improve","return"]).copy()
    if len(g)>=3:
        g["high"]=g.margin>=g.margin.quantile(2/3)
        g["improving"]=g.improve>=g.improve.quantile(2/3)
        for key,h in g.groupby(["high","improving"]):cross.append([str(nq),*key,len(h),h["return"].mean()])
save(pd.DataFrame(within,columns=["quarter","sector","n","rho"]),"within_sector_margin")
save(pd.DataFrame(cross,columns=["quarter","high","improving","n","return"]),"margin_groups")
import volume_events
volume_events.OUT=OUT
volume_events.main(eligibility=market.groupby("code").day.agg(list).to_dict(),calendar_path="stock/results/calendar.csv")
