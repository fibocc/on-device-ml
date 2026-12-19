/** 通用中文示例词典，用于原生模块不可用时的本地降级。 */

import type { SentimentResult } from '../types';

const NEGATIVE_WORDS = new Set([
  '失望', '糟糕', '损坏', '卡住', '不好用', '不舒服',
]);

/** 程度副词权重（影响最终置信度计算） */
const DEGREE_AMPLIFIERS = new Map<string, number>([
  ['非常', 2.0], ['特别', 1.8], ['极其', 2.0], ['太', 1.5],
  ['很', 1.3],  ['挺', 1.1],  ['有点', 0.6], ['稍微', 0.5],
  ['有些', 0.7], ['感觉', 0.8],
]);

/** 否定词（在负面词前出现会反转情感） */
const NEGATION_WORDS = new Set([
  '不', '没', '没有', '并不', '根本不', '完全不',
]);

/**
 * 基于词典的情感分析（降级方案）
 *
 * @param text 评论文本
 * @returns SentimentResult（fallback=true 标记）
 */
export function lexiconAnalyze(text: string): SentimentResult {
  if (!text || text.length < 3) {
    return makeResult('unknown', 0, true);
  }

  let negScore = 0;

  // 简单滑动窗口：检查每个负面词前是否有否定词
  for (const negWord of NEGATIVE_WORDS) {
    const idx = text.indexOf(negWord);
    if (idx === -1) continue;

    // 检查前 3 个字符是否有否定词
    const prefix = text.substring(Math.max(0, idx - 3), idx);
    const hasNegation = [...NEGATION_WORDS].some(n => prefix.includes(n));
    if (hasNegation) continue;

    // 检查前 3 个字符是否有程度副词
    let amplifier = 1.0;
    for (const [adv, weight] of DEGREE_AMPLIFIERS) {
      if (prefix.includes(adv)) {
        amplifier = weight;
        break;
      }
    }

    negScore += amplifier;
  }

  // 归一化到 [0, 1]
  const confidence = Math.min(negScore * 0.2, 0.88);

  if (negScore >= 3) return makeResult('negative', confidence, true);
  if (negScore >= 1) return makeResult('negative', Math.min(confidence, 0.65), true);
  return makeResult('neutral', 0.3, true);
}

function makeResult(
  label: SentimentResult['label'],
  confidence: number,
  fallback: boolean,
): SentimentResult {
  const negP = label === 'negative' ? confidence : Math.max(0, confidence - 0.3);
  return {
    label,
    confidence,
    scores: {
      negative: negP,
      neutral:  label === 'neutral' ? confidence : Math.max(0, 0.5 - negP),
      positive: Math.max(0, 1 - negP - 0.3),
    },
    fallback,
  };
}
