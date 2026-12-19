// BertTokenizer.swift
// 中文字符级 BERT Tokenizer
//
// 简化的字符级分词器，需与训练使用的 tokenizer 核对输出一致性。

import Foundation

final class BertTokenizer {

    // MARK: - Properties

    private let vocab: [String: Int]
    private let unknownId: Int32
    private let clsId: Int32
    private let sepId: Int32
    private let padId: Int32

    // MARK: - Init

    /// 从 bert_vocab.json 加载词表
    init?(vocabURL: URL) {
        guard
            let data = try? Data(contentsOf: vocabURL),
            let json = try? JSONSerialization.jsonObject(with: data) as? [String: Int]
        else {
            print("[BertTokenizer] ❌ 无法加载词表: \(vocabURL.path)")
            return nil
        }
        vocab = json
        unknownId = Int32(json["[UNK]"] ?? 100)
        clsId     = Int32(json["[CLS]"] ?? 101)
        sepId     = Int32(json["[SEP]"] ?? 102)
        padId     = Int32(json["[PAD]"] ?? 0)
    }

    // MARK: - Public API

    /// 将文本编码为 BERT 输入格式
    ///
    /// - Parameters:
    ///   - text:       待编码文本
    ///   - maxLength:  最大序列长度（含 [CLS] 和 [SEP]），默认 128
    /// - Returns:      (inputIds, attentionMask)，每个数组长度均为 maxLength
    func encode(text: String, maxLength: Int = 128) -> (inputIds: [Int32], attentionMask: [Int32]) {
        // 1. 字符级 tokenize
        var tokenIds: [Int32] = []
        let maxTokens = maxLength - 2  // 留出 [CLS] 和 [SEP] 的位置

        for char in text {
            if tokenIds.count >= maxTokens { break }
            let s = String(char).lowercased()
            let id = Int32(vocab[s] ?? Int(unknownId))
            tokenIds.append(id)
        }

        // 2. 拼接 [CLS] + tokens + [SEP]
        var inputIds: [Int32] = [clsId] + tokenIds + [sepId]
        var attentionMask: [Int32] = Array(repeating: 1, count: inputIds.count)

        // 3. Padding 到 maxLength
        let padCount = maxLength - inputIds.count
        inputIds     += Array(repeating: padId, count: padCount)
        attentionMask += Array(repeating: 0,    count: padCount)

        return (inputIds, attentionMask)
    }

    // MARK: - Debug

    /// 解码 token IDs 回字符串（调试用）
    func decode(ids: [Int32]) -> String {
        let reversedVocab = Dictionary(uniqueKeysWithValues: vocab.map { ($1, $0) })
        return ids
            .filter { $0 != padId && $0 != clsId && $0 != sepId }
            .compactMap { reversedVocab[Int($0)] }
            .joined()
    }
}
