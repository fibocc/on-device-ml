// OnDeviceSentimentModule.m
// Objective-C 桥接头：将 Swift Native Module 暴露给 React Native

#import <React/RCTBridgeModule.h>

@interface RCT_EXTERN_MODULE(OnDeviceSentimentModule, NSObject)

// 初始化模型（App 启动时调用一次）
RCT_EXTERN_METHOD(
  initialize:(RCTPromiseResolveBlock)resolve
  reject:(RCTPromiseRejectBlock)reject
)

// 情感分析
RCT_EXTERN_METHOD(
  analyze:(NSString *)text
  resolve:(RCTPromiseResolveBlock)resolve
  reject:(RCTPromiseRejectBlock)reject
)

@end
