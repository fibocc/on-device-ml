"""Prepare labeled sentiment data for training, validation, and testing."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Tuple

import pandas as pd
from rich.console import Console
from sklearn.model_selection import train_test_split

from sentiment_training.config import LABEL2ID

console = Console()


def clean_text(text: str) -> str:
    """清洗评论文本。"""
    if not isinstance(text, str):
        return ""
    # 移除 URL
    text = re.sub(r"https?://\S+", "", text)
    # 移除 HTML 标签
    text = re.sub(r"<[^>]+>", "", text)
    # 压缩连续空白
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_dataset(df: pd.DataFrame) -> pd.DataFrame:
    """清洗并过滤无效样本。"""
    df = df.copy()
    df["text"] = df["text"].apply(clean_text)
    # 过滤过短文本（< 5 字符）
    df = df[df["text"].str.len() >= 5]
    # 过滤过长文本（> 512 字符，截断前过滤极端值）
    df = df[df["text"].str.len() <= 512]
    return df.reset_index(drop=True)


def load_and_balance(path: str | Path, random_state: int = 42) -> pd.DataFrame:
    """Read text and label columns, clean the texts, and balance all three classes."""
    df = pd.read_csv(path, encoding="utf-8")
    if not {"text", "label"}.issubset(df.columns):
        raise ValueError("输入 CSV 必须包含 text 和 label 列。")

    df = df[["text", "label"]].dropna()
    if not df["label"].isin(LABEL2ID.values()).all():
        raise ValueError("label 必须是 0（负面）、1（中性）或 2（正面）。")

    df = clean_dataset(df)
    counts = df["label"].value_counts()
    if not set(LABEL2ID.values()).issubset(counts.index):
        raise ValueError("清洗后的数据必须包含负面、中性、正面三类样本。")

    min_count = int(counts.min())
    balanced = df.groupby("label").sample(n=min_count, random_state=random_state)
    return balanced.sample(frac=1, random_state=random_state).reset_index(drop=True)


def split_dataset(
    df: pd.DataFrame,
    train_ratio: float = 0.7,
    val_ratio: float = 0.1,
    test_ratio: float = 0.2,
    random_state: int = 42,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    按比例分层抽样分割数据集。

    Returns:
        (train_df, val_df, test_df)
    """
    assert abs(train_ratio + val_ratio + test_ratio - 1.0) < 1e-6

    train_val, test = train_test_split(
        df, test_size=test_ratio, stratify=df["label"], random_state=random_state
    )
    val_size = val_ratio / (train_ratio + val_ratio)
    train, val = train_test_split(
        train_val, test_size=val_size, stratify=train_val["label"], random_state=random_state
    )

    console.print(
        f"[bold]数据分割:[/bold] 训练 {len(train)} / 验证 {len(val)} / 测试 {len(test)}"
    )
    return train.reset_index(drop=True), val.reset_index(drop=True), test.reset_index(drop=True)


def save_splits(
    train: pd.DataFrame,
    val: pd.DataFrame,
    test: pd.DataFrame,
    output_dir: str | Path,
) -> None:
    """保存分割结果到 CSV。"""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    train.to_csv(out / "train.csv", index=False)
    val.to_csv(out / "val.csv", index=False)
    test.to_csv(out / "test.csv", index=False)
    console.print(f"[green]数据集已保存至:[/green] {out}")
