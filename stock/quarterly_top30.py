"""수집된 분기별 마지막 유효일의 시총 순위표를 만든다."""
def quarterly_table(market, out):
    import pandas as pd
    valid = market.loc[market.cap.gt(0), ["day","code","name","cap"]].copy()
    valid["quarter"] = pd.to_datetime(valid.day).dt.to_period("Q")
    last = valid.groupby("quarter").day.transform("max")
    sample = valid.loc[valid.day.eq(last)].sort_values(
        ["quarter","cap","code"], ascending=[True,False,True])
    rows = []
    for q, group in sample.groupby("quarter"):
        top = group.head(30)
        assert len(top)==30 and top.code.is_unique and top.name.notna().all()
        rows.append([str(q),top.day.iloc[0],len(group),*top.name])
    table = pd.DataFrame(rows,columns=["분기","기준일","순위 산정 종목 수",*[f"{n}위" for n in range(1,31)]])
    table.to_csv(out/"quarterly_top30.csv", index=False, encoding="utf-8-sig")
    return table
