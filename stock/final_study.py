"""발표의 동일 표본·확대 표본 실험과 시총 관측 주기 검산."""
from pathlib import Path
import sqlite3
import pandas as pd
import numpy as np
import study

OUT = Path("stock/results/final")
ROOT = Path("stock/results")
FEE = .0015


def frequencies():
    with sqlite3.connect("file:stock_archive.sqlite3?mode=ro", uri=True) as db:
        data = pd.read_sql_query("""select day,code,json_extract(fields,'$.name') name,
        json_extract(fields,'$.cap_100mn') cap from observations where
        substr(json_extract(fields,'$.page_date'),1,10)=replace(day,'-','.')
        and code glob '[0-9][0-9][0-9][0-9][0-9]0' and json_extract(fields,'$.sector_code') is not null
        and json_extract(fields,'$.market') in ('코스피','코스닥')""",db)
    data = data[data.day.isin(pd.read_csv(ROOT/'kospi_sessions.csv').day) & data.cap.gt(0)]
    dates = pd.to_datetime(data.day)
    tables = []
    for label, period in [('월',dates.dt.to_period('M')),('분기',dates.dt.to_period('Q')),
                          ('반기',dates.dt.year*2+(dates.dt.month>6).astype(int))]:
        ends = data.day.groupby(period).max()
        sample = data[data.day.isin(ends)].sort_values(['day','cap','code'],ascending=[True,False,True])
        ranked = sample.groupby('day').head(30).copy()
        ranked['frequency'] = label
        tables.append(ranked)
    result = pd.concat(tables)
    original = pd.read_csv(ROOT/'first_presentation/quarterly_top30.csv')
    assert tables[1].name.tolist()==original.iloc[:,3:].to_numpy().flatten().tolist()
    result.to_csv(OUT/'rank_frequency.csv',index=False)


def evaluate():
    fields = ['Date','Code','High','Low','Close','Volume','Amount']
    data = pd.concat([pd.read_parquet(p,columns=fields) for p in
                      sorted(Path('stock_history/raw/marcap').glob('*.parquet'))])
    data.columns = ['day','code','high','low','close','volume','amount']
    data.day = pd.to_datetime(data.day)
    data = data[data.day.le('2026-09-02')]
    assert not data.duplicated(['day','code']).any()
    data = data.set_index('day').sort_index()
    data = data[(data.volume>0)&(data.low>0)&(data.low<=data.close)&(data.close<=data.high)]
    fixed = pd.read_csv(ROOT/'universe.csv',dtype={'code':str}).code.tolist()
    rows, quarters, members = [], [], []
    for era in ('2019','2024'):
        if era=='2019':
            days = data.index.unique().sort_values()
        else:
            cal = pd.read_csv(ROOT/'calendar.csv')
            days = pd.DatetimeIndex(cal.loc[cal.calendar,'day'])
        warm = data[data.index.isin(days[:60])].groupby('code').amount.agg(['count','mean'])
        ranked = warm[warm['count']>=50].sort_index().sort_values('mean',ascending=False,kind='stable').index.tolist()
        frames = {}
        groups = [('상위'+str(n),ranked[:n]) for n in (50,100,300)]
        if era=='2024':
            groups.insert(0,('기존50',fixed))
        for group,codes in groups:
            assert len(codes)==int(group[2:])
            for code in codes:
                members.append((era,group,code))
                if code in frames:
                    continue
                f = data.loc[data.code.eq(code)].reindex(days).copy()
                close = f.close.to_numpy().copy()
                if code in study.ACTIONS:
                    date,ratio = study.ACTIONS[code]
                    f.loc[date:,['high','low','close']] *= ratio
                    f.loc[date:,'volume'] /= ratio
                frames[code]=(close,study.signals(f))
            px=np.stack([frames[c][0] for c in codes],axis=1)
            sig=np.stack([frames[c][1] for c in codes],axis=2)
            for end in ('2025-07-31','2026-09-02'):
                n=days.searchsorted(pd.Timestamp(end),side='right')
                for i,name in enumerate(study.NAMES):
                    daily,trades=study.simulate(days[:n],codes,px[:n],sig[min(i,4),:n],name,FEE,
                                                capital_per_code=1e8/len(codes))
                    e=pd.Series([v[3] for v in daily],index=days[60:n])
                    series=pd.concat([pd.Series([1e8],index=[days[59]]),e])
                    returns=[v[8] for v in trades]
                    rows.append((era,group,days[60].date(),end,name,len(e),len(trades),
                                 np.mean([v for v in returns if v>0]),np.mean([v for v in returns if v<0]),
                                 e.iloc[-1]-1e8,e.iloc[-1]/1e8-1,(1-series/series.cummax()).max(),daily[-1][4]))
                    prev=1e8
                    for q,g in e.groupby(e.index.to_period('Q')):
                        quarters.append((era,group,end,name,str(q),g.iloc[-1]/prev-1))
                        prev=g.iloc[-1]
    pd.DataFrame(rows,columns='era cohort start end strategy days trades avg_win avg_loss pnl ret mdd ending_position'.split()).to_csv(OUT/'performance.csv',index=False)
    pd.DataFrame(quarters,columns='era cohort end strategy quarter ret'.split()).to_csv(OUT/'quarterly.csv',index=False)
    pd.DataFrame(members,columns=['era','cohort','code']).to_csv(OUT/'members.csv',index=False)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    frequencies()
    evaluate()
