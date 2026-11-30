from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def draw(folder):
    data = pd.read_csv(folder / "volume_events.csv")
    selected = data.query("기준배수 == 2 and 중첩처리 == '전체' and 가격처리 == '급변제외' and 분기 == '전체'")
    pair = selected.set_index("구간").loc[["전5", "후5"]]
    with plt.rc_context({"font.family": "Malgun Gothic", "axes.spines.top": False,
                         "axes.spines.right": False, "axes.unicode_minus": False}):
        fig, ax = plt.subplots(figsize=(7.6, 4.0), layout="constrained")
        for offset, field, label, color in [
            (-.17, "사건수익률_pct", "거래량 급증일 기준", "#16766a"),
            (.17, "평시수익률_pct", "같은 종목의 평소", "#a6b3c3"),
        ]:
            bars = ax.bar(np.arange(2)+offset, pair[field], width=.32, label=label, color=color)
            ax.bar_label(bars, fmt="%.2f%%", padding=4)
        ax.set(xticks=[0,1], xticklabels=["급증 전 5거래일", "급증 후 5거래일"],
               ylabel="평균 주가 수익률 (%)", ylim=(0,5.4),
               title="거래량이 두 배로 늘기 전, 주가는 이미 올라 있었다")
        ax.legend(frameon=False)
        fig.savefig(folder / "volume_before_after.png", dpi=170)
        plt.close(fig)


if __name__ == "__main__":
    draw(Path(__file__).resolve().parent / "results/first_presentation")
