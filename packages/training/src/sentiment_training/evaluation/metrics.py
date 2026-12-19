"""
模型评估指标。

关注重点：负面类的 precision / recall / F1
  - Precision@负面：被标为负面的评论中，真正负面的比例（控制误触发）
  - Recall@负面：所有负面评论中，被识别出的比例（控制漏检）
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)

LABEL_NAMES = ["negative", "neutral", "positive"]
LABEL_NAMES_ZH = ["负面", "中性", "正面"]


def compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> Dict[str, float]:
    """
    计算核心评估指标（供 HuggingFace Trainer 的 compute_metrics 使用）。

    Returns:
        dict，包含 f1_negative / precision_negative / recall_negative / accuracy
    """
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_true, y_pred, average=None, labels=[0, 1, 2], zero_division=0
    )
    accuracy = float(np.mean(y_true == y_pred))

    return {
        # 负面类（主要关注）
        "precision_negative": float(precision[0]),
        "recall_negative":    float(recall[0]),
        "f1_negative":        float(f1[0]),
        # 整体
        "accuracy":           accuracy,
        # 各类
        "f1_neutral":         float(f1[1]),
        "f1_positive":        float(f1[2]),
        "f1_macro":           float(np.mean(f1)),
    }


def full_report(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    threshold_scores: Optional[np.ndarray] = None,
) -> str:
    """
    生成完整的分类报告。

    Args:
        y_true:            真实标签
        y_pred:            预测标签
        threshold_scores:  负面类概率分数（用于阈值分析）
    """
    lines = []
    lines.append("=" * 60)
    lines.append("分类报告")
    lines.append("=" * 60)
    # 只报告数据中实际存在的类别（避免无中性样本时报错）
    present_labels = sorted(set(y_true) | set(y_pred))
    present_names  = [LABEL_NAMES_ZH[i] for i in present_labels]
    lines.append(
        classification_report(
            y_true, y_pred,
            labels=present_labels,
            target_names=present_names,
            digits=4,
            zero_division=0,
        )
    )

    # 混淆矩阵
    cm = confusion_matrix(y_true, y_pred, labels=present_labels)
    lines.append("\n混淆矩阵（行=真实，列=预测）：")
    header = "         " + "  ".join(f"{n:^8}" for n in LABEL_NAMES_ZH)
    lines.append(header)
    for i, row in enumerate(cm):
        row_str = "  ".join(f"{v:^8}" for v in row)
        lines.append(f"  {LABEL_NAMES_ZH[i]:4} {row_str}")

    # 阈值分析（仅当传入概率分数时）
    if threshold_scores is not None:
        lines.append("\n阈值分析（负面类）：")
        lines.append(f"  {'阈值':>6}  {'Precision':>10}  {'Recall':>8}  {'触发率':>8}")
        for thresh in [0.50, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85]:
            triggered = threshold_scores >= thresh
            if triggered.sum() == 0:
                continue
            tp = ((y_true == 0) & triggered).sum()
            fp = ((y_true != 0) & triggered).sum()
            fn = ((y_true == 0) & ~triggered).sum()
            p = tp / (tp + fp) if (tp + fp) > 0 else 0
            r = tp / (tp + fn) if (tp + fn) > 0 else 0
            trigger_rate = triggered.mean()
            lines.append(f"  {thresh:>6.2f}  {p:>10.4f}  {r:>8.4f}  {trigger_rate:>8.4f}")

    return "\n".join(lines)


def badcase_analysis(
    texts: List[str],
    y_true: np.ndarray,
    y_pred: np.ndarray,
    n: int = 20,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Badcase 分析：输出误触发和漏检样本。

    Returns:
        (false_positives_df, false_negatives_df)
        false_positives: 正面/中性被预测为负面（误触发，最影响用户体验）
        false_negatives: 负面被预测为正面/中性（漏检）
    """
    df = pd.DataFrame({"text": texts, "true": y_true, "pred": y_pred})
    label_map = {0: "负面", 1: "中性", 2: "正面"}
    df["true_label"] = df["true"].map(label_map)
    df["pred_label"] = df["pred"].map(label_map)

    # 误触发：真实为正面/中性，预测为负面
    fp = df[(df["true"] != 0) & (df["pred"] == 0)].head(n)
    # 漏检：真实为负面，预测为正面/中性
    fn = df[(df["true"] == 0) & (df["pred"] != 0)].head(n)

    return fp, fn


def save_experiment_result(
    metrics: Dict[str, float],
    config: dict,
    experiment_name: str,
    experiments_base_dir: str = "experiments",
    extra_notes: str = "",
) -> Path:
    """
    将实验结果保存到 experiments/ 目录（训练留痕）。

    Returns:
        保存路径
    """
    date_str = datetime.now().strftime("%Y-%m-%d")
    exp_dir = Path(experiments_base_dir) / f"{date_str}_{experiment_name}"
    exp_dir.mkdir(parents=True, exist_ok=True)

    # 保存 metrics.json
    metrics_path = exp_dir / "metrics.json"
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "date": date_str,
                "experiment": experiment_name,
                "metrics": metrics,
                "config": config,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    # 保存 config.yaml
    import yaml
    config_path = exp_dir / "config.yaml"
    with open(config_path, "w", encoding="utf-8") as f:
        yaml.dump(config, f, allow_unicode=True, default_flow_style=False)

    # 生成 notes.md 模板（若不存在）
    notes_path = exp_dir / "notes.md"
    if not notes_path.exists():
        notes_content = f"""# 实验：{experiment_name}

## 动机
（填写本次实验目的）

## 关键配置
（与上次实验相比的变更）

## 结果摘要
- F1@负面：{metrics.get('f1_negative', 0):.4f}
- P@负面：{metrics.get('precision_negative', 0):.4f}
- R@负面：{metrics.get('recall_negative', 0):.4f}
- Accuracy：{metrics.get('accuracy', 0):.4f}

## 观察
{extra_notes or "（填写观察）"}

## 结论
（填写结论）

## 下一步
- [ ]
"""
        notes_path.write_text(notes_content, encoding="utf-8")

    print(f"实验结果已保存: {exp_dir}")
    return exp_dir
