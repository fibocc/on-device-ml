#!/usr/bin/env python3
"""Prepare a labeled CSV for training."""

import argparse
import sys
from pathlib import Path

TRAINING_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TRAINING_DIR / "src"))

from sentiment_training.data.prepare import load_and_balance, save_splits, split_dataset


def main():
    parser = argparse.ArgumentParser(description="预处理情感分类数据")
    parser.add_argument("--input", type=Path, default=TRAINING_DIR / "examples/synthetic_reviews.csv")
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    try:
        data = load_and_balance(args.input, random_state=args.seed)
        splits = split_dataset(data, random_state=args.seed)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    save_splits(*splits, output_dir=args.output_dir)


if __name__ == "__main__":
    main()
