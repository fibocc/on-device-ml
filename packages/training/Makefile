.PHONY: all prepare teacher distill evaluate export clean clean-all lint

PYTHON = python

# ── 完整流水线 ──────────────────────────────────────────────────
all:
	$(MAKE) prepare
	$(MAKE) teacher
	$(MAKE) distill
	$(MAKE) evaluate
	$(MAKE) export
	@echo ""
	@echo "✅ 完整训练流水线执行完毕"
	@echo "   产物目录: artifacts/"
	@echo "   - SentimentClassifier.mlpackage"
	@echo "   - bert_vocab.json"

# ── 各阶段 ──────────────────────────────────────────────────────
prepare:
	@echo "📂 Step 0/4: 数据预处理..."
	$(PYTHON) scripts/prepare_data.py

teacher:
	@echo "📚 Step 1/4: Teacher 模型微调..."
	$(PYTHON) scripts/train_teacher.py --config configs/teacher_config.yaml

distill:
	@echo "🎓 Step 2/4: Student 模型蒸馏..."
	$(PYTHON) scripts/distill_student.py --config configs/distill_config.yaml

evaluate:
	@echo "📊 Step 3/4: 模型评估..."
	$(PYTHON) scripts/evaluate.py \
		--model artifacts/student/best_model.pt \
		--save-experiment

export:
	@echo "📦 Step 4/4: 导出 Core ML..."
	$(PYTHON) scripts/export_coreml.py --config configs/export_config.yaml

# ── 开发工具 ────────────────────────────────────────────────────
lint:
	ruff check src/ scripts/
	black --check src/ scripts/

clean:
	rm -rf artifacts/*.pt artifacts/*.onnx
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete

clean-all: clean
	rm -rf artifacts/*.mlpackage artifacts/*.json
	@echo "⚠️  已删除所有产物，需重新运行 make all"
