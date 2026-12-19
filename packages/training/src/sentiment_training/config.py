"""配置加载与校验。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import yaml


# ── 标签映射 ─────────────────────────────────────────────────────────────────

LABEL2ID = {"negative": 0, "neutral": 1, "positive": 2}
ID2LABEL = {v: k for k, v in LABEL2ID.items()}
NUM_LABELS = 3


# ── 配置 dataclass ────────────────────────────────────────────────────────────

@dataclass
class ModelConfig:
    name: str = "hfl/chinese-roberta-wwm-ext"
    num_labels: int = NUM_LABELS
    label_names: List[str] = field(default_factory=lambda: list(LABEL2ID.keys()))


@dataclass
class DataConfig:
    train_path: str = "data/processed/train.csv"
    val_path: str = "data/processed/val.csv"
    test_path: str = "data/processed/test.csv"
    max_length: int = 128
    class_weights: List[float] = field(default_factory=lambda: [1.0, 1.0, 1.0])


@dataclass
class TrainingConfig:
    output_dir: str = "artifacts/teacher"
    num_train_epochs: int = 5
    per_device_train_batch: int = 32
    per_device_eval_batch: int = 64
    learning_rate: float = 2e-5
    weight_decay: float = 0.01
    warmup_ratio: float = 0.1
    label_smoothing_factor: float = 0.1
    fp16: bool = True
    evaluation_strategy: str = "epoch"
    save_strategy: str = "epoch"
    load_best_model_at_end: bool = True
    metric_for_best_model: str = "f1_negative"
    seed: int = 42


@dataclass
class DistillConfig:
    temperature: float = 4.0
    alpha: float = 0.7
    class_weights: List[float] = field(default_factory=lambda: [1.0, 1.0, 1.0])


@dataclass
class StudentArchConfig:
    vocab_size: int = 21128
    hidden_size: int = 256
    num_hidden_layers: int = 4
    num_attention_heads: int = 4
    intermediate_size: int = 1024
    hidden_dropout_prob: float = 0.1
    attention_probs_dropout_prob: float = 0.1
    max_position_embeddings: int = 512
    type_vocab_size: int = 2
    num_labels: int = NUM_LABELS


@dataclass
class ExportConfig:
    onnx_path: str = "artifacts/sentiment_student.onnx"
    onnx_opset: int = 17
    coreml_output_path: str = "artifacts/SentimentClassifier.mlpackage"
    vocab_output_path: str = "artifacts/bert_vocab.json"
    minimum_deployment_target: str = "iOS16"
    compute_units: str = "ALL"
    quantization_enabled: bool = True
    quantization_dtype: str = "int8"


@dataclass
class FullConfig:
    model: ModelConfig = field(default_factory=ModelConfig)
    data: DataConfig = field(default_factory=DataConfig)
    training: TrainingConfig = field(default_factory=TrainingConfig)
    distill: Optional[DistillConfig] = None
    student_arch: Optional[StudentArchConfig] = None
    export: Optional[ExportConfig] = None


# ── 加载函数 ──────────────────────────────────────────────────────────────────

def load_config(config_path: str | Path) -> dict:
    """从 YAML 文件加载配置，支持环境变量覆盖。"""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在: {path}")

    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # 支持环境变量覆盖（格式：SENTIMENT_<KEY>=<value>）
    for key, value in os.environ.items():
        if key.startswith("SENTIMENT_"):
            cfg_key = key[len("SENTIMENT_"):].lower()
            cfg[cfg_key] = value

    return cfg


def dict_to_dataclass(d: dict, cls):
    """将 dict 递归转换为 dataclass（浅层）。"""
    import dataclasses
    if not dataclasses.is_dataclass(cls):
        return d
    field_names = {f.name for f in dataclasses.fields(cls)}
    filtered = {k: v for k, v in d.items() if k in field_names}
    return cls(**filtered)
