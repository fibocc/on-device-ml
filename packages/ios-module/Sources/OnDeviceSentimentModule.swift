// OnDeviceSentimentModule.swift
// React Native Native Module：文本情感分析
//
// 功能：
//   - initialize()  加载 Core ML 模型 + Tokenizer（App 启动时调用一次）
//   - analyze(text) 推理：返回 {label, confidence, scores, latencyMs}
//
// 推理链路：
//   JS: OnDeviceSentimentModule.analyze(text)
//   ↓
//   Swift: tokenize → Core ML → softmax → return
//   ↓
//   Core ML 按设备能力选择计算单元

import CoreML
import Foundation

@objc(OnDeviceSentimentModule)
final class OnDeviceSentimentModule: NSObject {

    // MARK: - State

    private var model: MLModel?
    private var tokenizer: BertTokenizer?
    private let inferenceQueue = DispatchQueue(
        label: "on-device-ml.sentiment.inference",
        qos: .userInitiated
    )
    private let maxLength = 128

    // MARK: - Initialize

    /// 加载 Core ML 模型和 tokenizer
    /// 在 App 启动时异步调用一次
    @objc func initialize(
        _ resolve: @escaping RCTPromiseResolveBlock,
        reject: @escaping RCTPromiseRejectBlock
    ) {
        inferenceQueue.async { [weak self] in
            guard let self else { return }
            do {
                // 1. 加载 Core ML 模型
                guard let modelURL = Bundle.main.url(
                    forResource: "SentimentClassifier",
                    withExtension: "mlmodelc"
                ) else {
                    throw NSError(
                        domain: "OnDeviceSentiment",
                        code: 1001,
                        userInfo: [NSLocalizedDescriptionKey: "SentimentClassifier.mlmodelc 不存在，请确认已添加到 Xcode target"]
                    )
                }

                let config = MLModelConfiguration()
                config.computeUnits = .all
                self.model = try MLModel(contentsOf: modelURL, configuration: config)

                // 2. 加载 tokenizer vocab
                guard let vocabURL = Bundle.main.url(
                    forResource: "bert_vocab",
                    withExtension: "json"
                ) else {
                    throw NSError(
                        domain: "OnDeviceSentiment",
                        code: 1002,
                        userInfo: [NSLocalizedDescriptionKey: "bert_vocab.json 不存在"]
                    )
                }

                guard let tokenizer = BertTokenizer(vocabURL: vocabURL) else {
                    throw NSError(
                        domain: "OnDeviceSentiment",
                        code: 1003,
                        userInfo: [NSLocalizedDescriptionKey: "Tokenizer 初始化失败"]
                    )
                }
                self.tokenizer = tokenizer

                print("[OnDeviceSentiment] ✅ 初始化完成")
                resolve(["status": "ok"])

            } catch {
                print("[OnDeviceSentiment] ❌ 初始化失败: \(error.localizedDescription)")
                reject("INIT_FAIL", error.localizedDescription, error)
            }
        }
    }

    // MARK: - Analyze

    /// 分析文本情感
    ///
    /// - Returns JS 侧：
    ///   {
    ///     label: "negative" | "neutral" | "positive" | "unknown",
    ///     confidence: number,
    ///     scores: { negative: number, neutral: number, positive: number },
    ///     latencyMs: number,
    ///     fallback: false
    ///   }
    @objc func analyze(
        _ text: String,
        resolve: @escaping RCTPromiseResolveBlock,
        reject: @escaping RCTPromiseRejectBlock
    ) {
        // 文本过短，直接返回 unknown
        guard text.count >= 5 else {
            resolve(unknownResult())
            return
        }

        // 模型未加载，降级返回
        guard let model = self.model, let tokenizer = self.tokenizer else {
            resolve(fallbackResult(text: text))
            return
        }

        inferenceQueue.async {
            let startTime = CFAbsoluteTimeGetCurrent()
            do {
                // 1. Tokenize
                let (inputIds, attentionMask) = tokenizer.encode(
                    text: text.prefix(256).description,  // 截断超长文本
                    maxLength: self.maxLength
                )

                // 2. 构建 Core ML 输入
                let inputIdsArray    = try self.makeMLArray(from: inputIds)
                let attentionMaskArr = try self.makeMLArray(from: attentionMask)

                let features = try MLDictionaryFeatureProvider(dictionary: [
                    "input_ids":      MLFeatureValue(multiArray: inputIdsArray),
                    "attention_mask": MLFeatureValue(multiArray: attentionMaskArr),
                ])

                // 3. Core ML 推理
                let output = try model.prediction(from: features)

                guard let logitsMLA = output.featureValue(for: "logits")?.multiArrayValue else {
                    throw NSError(domain: "OnDeviceSentiment", code: 2001,
                                  userInfo: [NSLocalizedDescriptionKey: "logits 输出为空"])
                }

                // 4. Softmax → 置信度
                let rawLogits = (0..<3).map { logitsMLA[$0].doubleValue }
                let scores    = self.softmax(rawLogits)
                let maxIdx    = scores.indices.max(by: { scores[$0] < scores[$1] })!
                let labels    = ["negative", "neutral", "positive"]

                let latencyMs = (CFAbsoluteTimeGetCurrent() - startTime) * 1000

                resolve([
                    "label":      labels[maxIdx],
                    "confidence": scores[maxIdx],
                    "scores": [
                        "negative": scores[0],
                        "neutral":  scores[1],
                        "positive": scores[2],
                    ],
                    "latencyMs": latencyMs,
                    "fallback":  false,
                ] as [String: Any])

            } catch {
                print("[OnDeviceSentiment] 推理失败: \(error.localizedDescription)")
                // 推理失败降级，不 reject（避免 JS 侧需要 try-catch）
                resolve(self.fallbackResult(text: text))
            }
        }
    }

    // MARK: - Helpers

    private func makeMLArray(from values: [Int32]) throws -> MLMultiArray {
        let array = try MLMultiArray(
            shape: [1, NSNumber(value: values.count)],
            dataType: .int32
        )
        for (i, v) in values.enumerated() {
            array[i] = NSNumber(value: v)
        }
        return array
    }

    private func softmax(_ logits: [Double]) -> [Double] {
        let maxVal = logits.max() ?? 0
        let exps   = logits.map { exp($0 - maxVal) }
        let sum    = exps.reduce(0, +)
        return exps.map { $0 / (sum + 1e-9) }
    }

    /// 简易词典降级（模型未加载时）
    private func fallbackResult(text: String) -> [String: Any] {
        let negWords = ["失望", "糟糕", "损坏", "卡住", "不好用", "不舒服"]
        let negCount = negWords.filter { text.contains($0) }.count
        let confidence = min(Double(negCount) * 0.25, 0.85)
        let isNeg = negCount >= 2

        return [
            "label":      isNeg ? "negative" : "unknown",
            "confidence": confidence,
            "scores": ["negative": confidence, "neutral": 1.0 - confidence, "positive": 0.0],
            "fallback":   true,
        ]
    }

    private func unknownResult() -> [String: Any] {
        return [
            "label": "unknown", "confidence": 0.0,
            "scores": ["negative": 0.0, "neutral": 0.0, "positive": 0.0],
            "latencyMs": 0.0, "fallback": false,
        ]
    }

    // MARK: - RCT

    @objc static func requiresMainQueueSetup() -> Bool { false }
}
