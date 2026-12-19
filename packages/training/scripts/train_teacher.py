#!/usr/bin/env python3
"""
Teacher 模型微调脚本。

用法：
    python scripts/train_teacher.py --config configs/teacher_config.yaml
"""

import argparse
import sys
from pathlib import Path

import pandas as pd
import torch
from torch.utils.data import DataLoader
from transformers import TrainingArguments

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sentiment_training.config import load_config
from sentiment_training.data import BertDataset, collate_fn
from sentiment_training.evaluation import compute_metrics, save_experiment_result
from sentiment_training.models import build_teacher_model
from sentiment_training.training import SentimentTrainer


def main():
    parser = argparse.ArgumentParser(description="Teacher 模型微调")
    parser.add_argument("--config", default="configs/teacher_config.yaml")
    args = parser.parse_args()

    cfg = load_config(args.config)
    data_cfg = cfg["data"]
    train_cfg = cfg["training"]
    model_cfg = cfg["model"]

    print(f"配置加载完毕: {args.config}")
    print(f"基础模型: {model_cfg['name']}")

    # 1. 加载模型
    model, tokenizer = build_teacher_model(model_cfg["name"])

    # 2. 加载数据
    train_df = pd.read_csv(data_cfg["train_path"])
    val_df   = pd.read_csv(data_cfg["val_path"])
    print(f"训练集: {len(train_df)} 条 | 验证集: {len(val_df)} 条")

    train_dataset = BertDataset(train_df, tokenizer, max_length=data_cfg["max_length"])
    val_dataset   = BertDataset(val_df,   tokenizer, max_length=data_cfg["max_length"])

    # 3. 训练参数
    output_dir = train_cfg["output_dir"]
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # warmup_ratio → warmup_steps（transformers 5.2+ 弃用 warmup_ratio）
    total_steps = (len(train_dataset) // train_cfg["per_device_train_batch"]) * train_cfg["num_train_epochs"]
    warmup_steps = int(total_steps * train_cfg.get("warmup_ratio", 0.1))

    training_args = TrainingArguments(
        output_dir=output_dir,
        num_train_epochs=train_cfg["num_train_epochs"],
        per_device_train_batch_size=train_cfg["per_device_train_batch"],
        per_device_eval_batch_size=train_cfg["per_device_eval_batch"],
        learning_rate=train_cfg["learning_rate"],
        weight_decay=train_cfg["weight_decay"],
        warmup_steps=warmup_steps,
        label_smoothing_factor=train_cfg.get("label_smoothing_factor", 0.0),
        fp16=train_cfg.get("fp16", False) and torch.cuda.is_available(),
        eval_strategy=train_cfg.get("eval_strategy", "epoch"),
        save_strategy=train_cfg["save_strategy"],
        load_best_model_at_end=train_cfg["load_best_model_at_end"],
        metric_for_best_model=train_cfg["metric_for_best_model"],
        greater_is_better=True,
        report_to=cfg.get("logging", {}).get("report_to", "none"),
        seed=train_cfg.get("seed", 42),
        logging_steps=cfg.get("logging", {}).get("logging_steps", 50),
    )

    # 4. 创建 Trainer
    trainer = SentimentTrainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=val_dataset,
        class_weights=data_cfg.get("class_weights"),
    )

    # 5. 训练
    print("\n开始 Teacher 微调...")
    trainer.train()

    # 6. 在测试集上最终评估
    test_df = pd.read_csv(data_cfg["test_path"])
    test_dataset = BertDataset(test_df, tokenizer, max_length=data_cfg["max_length"])
    results = trainer.evaluate(eval_dataset=test_dataset)
    print(f"\n测试集结果: {results}")

    # 7. 保存最优模型
    best_model_path = Path(output_dir) / "best_model"
    trainer.save_model(str(best_model_path))
    tokenizer.save_pretrained(str(best_model_path))
    print(f"最优模型已保存: {best_model_path}")

    # 8. 保存实验留痕
    exp_name = cfg.get("logging", {}).get("experiment_name", "teacher-finetune")
    save_experiment_result(
        metrics={k.replace("eval_", ""): v for k, v in results.items() if isinstance(v, float)},
        config=cfg,
        experiment_name=exp_name,
    )


if __name__ == "__main__":
    main()
