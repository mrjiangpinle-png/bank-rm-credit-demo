"""评分卡检验：KS、AUC 与分数段违约率（不依赖机器学习库，便于讲清计算过程）。"""

from __future__ import annotations

import pandas as pd


def score_curve(df: pd.DataFrame, score_col: str = "预估风险评分", target_col: str = "是否违约") -> pd.DataFrame:
    """从低分到高分累计，返回每个分数点捕获的违约客户占比和正常客户占比。"""
    grouped = df.groupby(score_col)[target_col].agg(["sum", "count"]).sort_index()
    bad, good = grouped["sum"], grouped["count"] - grouped["sum"]
    if bad.sum() == 0 or good.sum() == 0:
        raise ValueError("样本中需要同时包含违约和正常客户")
    curve = pd.DataFrame({
        "评分": grouped.index,
        "累计违约占比": (bad.cumsum() / bad.sum()).values,
        "累计正常占比": (good.cumsum() / good.sum()).values,
    })
    curve["差值"] = curve["累计违约占比"] - curve["累计正常占比"]
    return curve


def ks_auc(curve: pd.DataFrame) -> tuple[float, float, float]:
    """返回（KS，KS 对应分数，AUC）。AUC 用梯形面积计算。"""
    best = curve.loc[curve["差值"].idxmax()]
    x = [0.0, *curve["累计正常占比"]]
    y = [0.0, *curve["累计违约占比"]]
    auc = sum((x[i] - x[i - 1]) * (y[i] + y[i - 1]) / 2 for i in range(1, len(x)))
    return float(best["差值"]), float(best["评分"]), float(auc)


def score_band_table(df: pd.DataFrame, score_col: str = "预估风险评分", target_col: str = "是否违约") -> pd.DataFrame:
    """按分数段统计客户数和违约率，检查分数越低违约率是否越高。"""
    bands = pd.cut(df[score_col], [-1, 59, 69, 79, 89, 100], labels=["60 以下", "60–69", "70–79", "80–89", "90–100"])
    table = df.groupby(bands, observed=True)[target_col].agg(客户数="count", 违约数="sum", 违约率="mean").reset_index()
    table.columns = ["分数段", "客户数", "违约数", "违约率"]
    return table
