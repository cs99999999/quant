#!/usr/bin/env python3
"""
快速启动 - 一键运行回测
======================
"""
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.engine import TradingEngine
from strategy.trend.dual_ma import DualMAStrategy
from strategy.momentum.rsi_macd import RSIMACDStrategy
from strategy.rotation.etf_rotation import ETFRotationStrategy


def main():
    """快速回测示例"""
    
    # 1. 初始化引擎
    engine = TradingEngine("config/settings.yaml")
    
    # 2. 选择策略（三选一）
    
    # 策略1: 双均线趋势
    # strategy = DualMAStrategy({'fast_period': 5, 'slow_period': 20})
    
    # 策略2: RSI + MACD 动量
    strategy = RSIMACDStrategy()
    
    # 策略3: ETF 轮动
    # strategy = ETFRotationStrategy()
    
    engine.set_strategy(strategy)
    
    # 3. 拉取数据
    symbols = ['000001', '600036', '601318']  # 平安银行、招商银行、中国平安
    print(f"\n📥 拉取数据: {symbols}")
    
    data = engine.fetch_data(
        symbols=symbols,
        freq='daily',
        start_date='20240101',
        use_cache=True
    )
    
    if not data:
        print("❌ 无数据")
        return
    
    # 4. 运行回测
    print(f"\n🏃 运行回测...")
    results = engine.run_backtest(data)
    
    # 5. 输出结果
    metrics = results.get('metrics', {})
    print(f"\n{'='*50}")
    print(f"📊 回测结果 - {strategy.name}")
    print(f"{'='*50}")
    print(f"💰 总收益:    {metrics.get('total_return', 0):+.2f}%")
    print(f"📈 年化收益:  {metrics.get('annual_return', 0):+.2f}%")
    print(f"📉 最大回撤:  {metrics.get('max_drawdown', 0):.2f}%")
    print(f"⚡ 夏普比率:  {metrics.get('sharpe_ratio', 0):.2f}")
    print(f"🎯 胜率:      {metrics.get('win_rate', 0):.1f}%")
    print(f"🔢 交易次数:  {metrics.get('total_trades', 0)}")
    print(f"⏱️ 耗时:      {results.get('elapsed_seconds', 0):.2f}秒")
    
    # 6. 打印交易记录
    trades = results.get('trades', [])
    if trades:
        print(f"\n📋 最近10笔交易:")
        print("-" * 60)
        for t in trades[-10:]:
            print(f"  {t['time']} | {t['action']:4s} | {t['symbol']} | "
                  f"价格: {t['price']:.2f} | 数量: {t['quantity']}")


if __name__ == '__main__':
    main()
