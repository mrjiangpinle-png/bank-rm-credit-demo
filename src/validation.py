"""评分卡检验：KS、AUC、分数段违约率、准入阈值模拟与分客群对比。"""

from __future__ import annotations

from typing import Any

import pandas as pd

STABLE_OCCUPATIONS = ("国企/机关/事业单位", "上市/大型民企职员", "普通民企职员")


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


def cutoff_metrics(
    df: pd.DataFrame, threshold: int, score_col: str = "预估风险评分", target_col: str = "是否违约",
) -> dict[str, Any]:
    """测算指定准入分数线下的通过率与风险指标。

    与实际初筛一致：先排除触发红线的客户，再看分数是否达到 threshold。
    """
    total = len(df)
    total_bad = int(df[target_col].sum())
    total_good = total - total_bad
    if total == 0:
        raise ValueError("样本为空")

    veto = df["触发红线"].astype(bool) if "触发红线" in df else pd.Series(False, index=df.index)
    passed = (df[score_col] >= threshold) & ~veto
    approved, rejected = df[passed], df[~passed]

    approved_cnt = len(approved)
    rejected_cnt = len(rejected)
    approved_bad = int(approved[target_col].sum()) if approved_cnt else 0
    rejected_bad = int(rejected[target_col].sum()) if rejected_cnt else 0
    rejected_good = rejected_cnt - rejected_bad

    return {
        "准入分数线": threshold,
        "通过客户数": approved_cnt,
        "拒绝客户数": rejected_cnt,
        "红线拦截数": int(veto.sum()),
        "通过率": approved_cnt / total,
        "拒绝率": rejected_cnt / total,
        "通过客群违约数": approved_bad,
        "通过客群违约率": (approved_bad / approved_cnt) if approved_cnt else 0.0,
        "拦截坏客户数": rejected_bad,
        "坏客户拦截率": (rejected_bad / total_bad) if total_bad else 0.0,
        "误伤好客户数": rejected_good,
        "误伤好客户率": (rejected_good / total_good) if total_good else 0.0,
    }


def cutoff_curve(
    df: pd.DataFrame, start: int = 40, end: int = 95,
    score_col: str = "预估风险评分", target_col: str = "是否违约",
) -> pd.DataFrame:
    """生成不同准入分数线下的通过率与通过客群违约率曲线表。"""
    return pd.DataFrame([cutoff_metrics(df, t, score_col, target_col) for t in range(start, end + 1)])


def segment_validation_table(
    df: pd.DataFrame, score_col: str = "预估风险评分", target_col: str = "是否违约",
) -> pd.DataFrame:
    """对比工薪稳定客群与波动收入客群的违约率、KS 与 AUC。"""
    segment = df["职业类型"].apply(lambda occ: "工薪稳定客群" if occ in STABLE_OCCUPATIONS else "波动收入客群（小微/自由职业）")
    rows: list[dict[str, Any]] = []
    for name in ("工薪稳定客群", "波动收入客群（小微/自由职业）"):
        sub = df[segment == name]
        if sub.empty:
            continue
        bad_cnt = int(sub[target_col].sum())
        good_cnt = len(sub) - bad_cnt
        if bad_cnt > 0 and good_cnt > 0:
            ks, _, auc = ks_auc(score_curve(sub, score_col, target_col))
        else:
            ks, auc = 0.0, 0.5
        rows.append({
            "客群": name,
            "客户数": len(sub),
            "违约数": bad_cnt,
            "违约率": bad_cnt / len(sub),
            "平均评分": float(sub[score_col].mean()),
            "KS": ks,
            "AUC": auc,
        })
    return pd.DataFrame(rows)
