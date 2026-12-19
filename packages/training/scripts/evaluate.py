#!/usr/bin/env python3
"""
模型评估脚本：在测试集上输出聚合指标。

用法：
    python scripts/evaluate.py --model artifacts/student/best_model.pt
    python scripts/evaluate.py --model artifacts/student/best_model.pt --save-experiment
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader
from transformers import BertTokenizerFast

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sentiment_training.data import BertDataset, collate_fn
from sentiment_training.evaluation import compute_metrics, save_experiment_result
from sentiment_training.evaluation.metrics import full_report
from sentiment_training.models import build_student_model


def main():
    parser = argparse.ArgumentParser(description="模型评估")
    parser.add_argument("--model", default="artifacts/student/best_model.pt")
    parser.add_argument("--tokenizer", default="artifacts/student")
    parser.add_argument("--test-data", default="data/processed/test.csv")
    parser.add_argument("--max-length", type=int, default=128)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--save-experiment", action="store_true",
                        help="保存评估结果到 experiments/")
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    # 1. 加载模型
    print(f"加载模型: {args.model}")
    model = build_student_model()
    model.load_state_dict(torch.load(args.model, map_location=device, weights_only=True))
    model.to(device)
    model.eval()

    # 2. 加载 tokenizer
    tokenizer = BertTokenizerFast.from_pretrained(args.tokenizer)

    # 3. 加载测试数据
    test_df = pd.read_csv(args.test_data)
    print(f"测试集: {len(test_df)} 条")

    dataset = BertDataset(test_df, tokenizer, max_length=args.max_length)
    loader = DataLoader(dataset, batch_size=args.batch_size, collate_fn=collate_fn)

    # 4. 推理
    all_logits, all_labels = [], []
    with torch.no_grad():
        for batch in loader:
            logits = model(
                input_ids=batch["input_ids"].to(device),
                attention_mask=batch["attention_mask"].to(device),
            ).logits
            all_logits.append(logits.cpu())
            all_labels.append(batch["labels"].cpu())

    all_logits = torch.cat(all_logits)
    all_labels = torch.cat(all_labels).numpy()
    all_probs  = F.softmax(all_logits, dim=-1).numpy()
    all_preds  = all_logits.argmax(dim=-1).numpy()
    neg_scores = all_probs[:, 0]  # 负面类概率

    # 5. 打印完整报告
    print("\n" + full_report(all_labels, all_preds, threshold_scores=neg_scores))

    # 6. 保存实验留痕
    if args.save_experiment:
        metrics = compute_metrics(all_labels, all_preds)
        save_experiment_result(
            metrics=metrics,
            config={"model_path": args.model, "test_data": args.test_data},
            experiment_name="evaluation",
        )


if __name__ == "__main__":
    main()
