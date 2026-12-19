/** React Native 端侧情感分析服务。原生模块不可用时使用本地词典。 */

import { NativeModules, Platform } from 'react-native';

import type { SentimentConfig, SentimentResult } from './types';
import { lexiconAnalyze } from './utils/lexicon';

const { OnDeviceSentimentModule } = NativeModules;

const DEFAULT_CONFIG: SentimentConfig = {
  minTextLength: 5,
  debounceMs: 300,
};

export class SentimentService {
  private static instance: SentimentService;

  private config: SentimentConfig;
  private initialized = false;
  private debounceTimer: ReturnType<typeof setTimeout> | null = null;

  private constructor(config: Partial<SentimentConfig> = {}) {
    this.config = { ...DEFAULT_CONFIG, ...config };
  }

  static getInstance(config?: Partial<SentimentConfig>): SentimentService {
    if (!SentimentService.instance) {
      SentimentService.instance = new SentimentService(config);
    }
    return SentimentService.instance;
  }

  // ── 初始化 ─────────────────────────────────────────────────────────────────

  /**
   * 加载 Core ML 模型（App 启动时调用一次，异步非阻塞）
   */
  async init(): Promise<void> {
    if (this.initialized) return;

    // 非 iOS 平台仅使用词典降级
    if (Platform.OS !== 'ios') {
      this.initialized = true;
      return;
    }

    if (!OnDeviceSentimentModule) {
      console.warn('[SentimentService] OnDeviceSentimentModule 未找到，将使用词典降级');
      this.initialized = true;
      return;
    }

    try {
      await OnDeviceSentimentModule.initialize();
      this.initialized = true;
      console.log('[SentimentService] ✅ Core ML 模型加载完成');
    } catch (e) {
      // 加载失败不崩溃，后续走词典降级
      console.warn('[SentimentService] 模型加载失败，将使用词典降级', e);
      this.initialized = true;
    }
  }

  // ── 核心分析 ───────────────────────────────────────────────────────────────

  /**
   * 用户点击「提交」时调用（异步）
   */
  async analyzeOnSubmit(text: string): Promise<SentimentResult> {
    if (text.length < this.config.minTextLength) {
      return this.unknownResult();
    }
    return this.doAnalyze(text);
  }

  /**
   * 实时防抖分析（停止输入 debounceMs 后触发，结果通过回调返回）
   */
  analyzeWithDebounce(
    text: string,
    onResult: (result: SentimentResult) => void,
    debounceMs?: number,
  ): void {
    const delay = debounceMs ?? this.config.debounceMs;
    if (this.debounceTimer) clearTimeout(this.debounceTimer);
    if (text.length < this.config.minTextLength) return;

    this.debounceTimer = setTimeout(async () => {
      try {
        const result = await this.doAnalyze(text);
        onResult(result);
      } catch {
        // 静默失败，不影响用户输入体验
      }
    }, delay);
  }

  /** 取消防抖（用户清空文本时调用） */
  cancelDebounce(): void {
    if (this.debounceTimer) {
      clearTimeout(this.debounceTimer);
      this.debounceTimer = null;
    }
  }

  // ── 内部 ───────────────────────────────────────────────────────────────────

  private async doAnalyze(text: string): Promise<SentimentResult> {
    // iOS + Native Module 可用 → Core ML
    if (Platform.OS === 'ios' && OnDeviceSentimentModule) {
      try {
        return await OnDeviceSentimentModule.analyze(text);
      } catch {
        // 推理异常降级
      }
    }
    // 降级：词典
    return lexiconAnalyze(text);
  }

  private unknownResult(): SentimentResult {
    return {
      label: 'unknown',
      confidence: 0,
      scores: { negative: 0, neutral: 0, positive: 0 },
    };
  }
}
