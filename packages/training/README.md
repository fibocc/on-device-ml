# 训练与导出

需要 Python 3.10+。训练使用 PyTorch 和 Transformers。导出及 Core ML 验证建议在 macOS 上执行。

```sh
python -m pip install -e "."
make prepare
```

`make prepare` 读取 `examples/synthetic_reviews.csv` 并生成 `data/processed/{train,val,test}.csv`。示例文本用于验证流程，实际训练请使用有权使用的数据。

```sh
python scripts/prepare_data.py --input data/raw/reviews.csv
```

输入 CSV 须包含 `text,label`。标签为 `0`（负面）、`1`（中性）、`2`（正面）。每类需要有足够样本供分层切分。

```sh
make teacher    # 微调 Teacher，首次运行需获取配置指定的底座
make distill    # 蒸馏 Student
make evaluate   # 输出聚合评估指标
make export     # 转换为 Core ML，可按配置选择是否量化
```

`make all` 包含预处理，并使用默认合成输入。自备数据时，完成预处理后按上述顺序运行各阶段。实验指标和配置保存在 `experiments/`，模型资产保存在 `artifacts/`。

导出后按 [iOS 集成说明](../ios-module/README.md) 添加 `artifacts/SentimentClassifier.mlpackage` 和 `artifacts/bert_vocab.json`。
