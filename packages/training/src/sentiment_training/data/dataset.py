"""PyTorch Dataset 与 DataLoader 工具。"""

from __future__ import annotations

from typing import Dict, List

import pandas as pd
import torch
from torch.utils.data import Dataset
from transformers import BertTokenizerFast


class BertDataset(Dataset):
    """BERT 文本分类 Dataset。"""

    def __init__(
        self,
        df: pd.DataFrame,
        tokenizer: BertTokenizerFast,
        max_length: int = 128,
    ) -> None:
        """
        Args:
            df:          含 'text' 和 'label' 列的 DataFrame
            tokenizer:   HuggingFace BertTokenizerFast
            max_length:  最大 token 长度
        """
        self.texts: List[str] = df["text"].tolist()
        self.labels: List[int] = df["label"].tolist()
        self.tokenizer = tokenizer
        self.max_length = max_length

    def __len__(self) -> int:
        return len(self.texts)

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        encoding = self.tokenizer(
            self.texts[idx],
            max_length=self.max_length,
            padding="max_length",
            truncation=True,
            return_tensors="pt",
        )
        return {
            "input_ids":      encoding["input_ids"].squeeze(0),       # [max_length]
            "attention_mask": encoding["attention_mask"].squeeze(0),  # [max_length]
            "labels":         torch.tensor(self.labels[idx], dtype=torch.long),
        }


def collate_fn(batch: List[Dict[str, torch.Tensor]]) -> Dict[str, torch.Tensor]:
    """自定义 collate，将 list of dict 合并为 batched tensors。"""
    return {
        key: torch.stack([item[key] for item in batch])
        for key in batch[0]
    }
