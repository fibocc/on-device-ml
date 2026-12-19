/** 情感标签 */
export type SentimentLabel = 'negative' | 'neutral' | 'positive' | 'unknown';

/** 推理结果 */
export interface SentimentResult {
  /** 情感标签 */
  label: SentimentLabel;
  /** 最高类的置信度 [0, 1] */
  confidence: number;
  /** 三类分数，词典降级时为启发式估计 */
  scores: {
    negative: number;
    neutral: number;
    positive: number;
  };
  /** 端侧推理耗时（ms） */
  latencyMs?: number;
  /** true = 模型未加载，使用词典降级 */
  fallback?: boolean;
}

/** SentimentService 配置 */
export interface SentimentConfig {
  /** 分析前最短文本长度（字符数） */
  minTextLength: number;
  /** 防抖延迟（ms） */
  debounceMs: number;
}
