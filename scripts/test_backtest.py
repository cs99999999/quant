#!/usr/bin/env python3
"""
回测测试 - 用模拟数据验证框架
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd
import numpy as np
from datetime import datetime, timedelta

from core.engine import TradingEngine
from strategy.trend.dual_ma import DualMAStrategy
from strategy.momentum.rsi_macd import RSIMACDStrategy
from backtest.metrics import print_metrics


def generate_mock_data(symbol: str, days: int = 500, seed: int = 42) -> pd.DataFrame:
    """生成模拟股票数据"""
    np.random.seed(seed + hash(symbol) % 10000)
    
    dates = pd.date_range(end=datetime.now(), periods=days, freq='B')
    
    # 模拟价格走势
    returns = np.random.normal(0.0005, 0.02, days)  # 日均涨0.05%，波动2%
    price = 10.0  # 起始价格
    prices = [price]
    for r in returns[1:]:
        price *= (1 + r)
        prices.append(price)
    
    prices = np.array(prices)
    
    # 生成 OHLCV
    high = prices * (1 + np.abs(np.random.normal(0, 0.01, days)))
    low = prices * (1 - np.abs(np.random.normal(0, 0.01, days)))
    open_price = prices * (1 + np.random.normal(0, 0.005, days))
    volume = np.random.randint(100000, 5000000, days).astype(float)
    
    df = pd.DataFrame({
        'open': open_price,
        'high': high,
        'low': low,
        'close': prices,
        'volume': volume,
        'amount': prices * volume,
        'symbol': symbol,
        'freq': 'daily',
    }, index=dates)
    
    df.index.name = 'date'
    return df


def main():
    print("=" * 60)
    print("🚀 量化框架回测测试（模拟数据）")
    print("=" * 60)
    
    # 生成模拟数据
    symbols = ['000001', '600036', '601318']
    data = {}
    for sym in symbols:
        data[sym] = generate_mock_data(sym, days=500)
        print(f"  {sym}: {len(data[sym])} 条K线")
    
    # 测试1: 双均线策略
    print("\n" + "=" * 60)
    print("📊 测试1: 双均线趋势策略")
    print("=" * 60)
    
    engine = TradingEngine()
    strategy1 = DualMAStrategy({'fast_period': 5, 'slow_period': 20})
    engine.set_strategy(strategy1)
    results1 = engine.run_backtest(data)
    
    # 测试2: RSI + MACD 策略
    print("\n" + "=" * 60)
    print("📊 测试2: RSI + MACD 动量策略")
    print("=" * 60)
    
    engine2 = TradingEngine()
    strategy2 = RSIMACDStrategy()
    engine2.set_strategy(strategy2)
    results2 = engine2.run_backtest(data)
    
    # 对比结果
    print("\n" + "=" * 60)
    print("📈 策略对比")
    print("=" * 60)
    
    m1 = results1.get('metrics', {})
    m2 = results2.get('metrics', {})
    
    print(f"\n{'指标':<15} {'双均线':<12} {'RSI+MACD':<12}")
    print("-" * 40)
    print(f"{'总收益':<15} {m1.get('total_return', 0):>+10.2f}% {m2.get('total_return', 0):>+10.2f}%")
    print(f"{'年化收益':<15} {m1.get('annual_return', 0):>+10.2f}% {m2.get('annual_return', 0):>+10.2f}%")
    print(f"{'夏普比率':<15} {m1.get('sharpe_ratio', 0):>10.2f}  {m2.get('sharpe_ratio', 0):>10.2f}")
    print(f"{'最大回撤':<15} {m1.get('max_drawdown', 0):>10.2f}% {m2.get('max_drawdown', 0):>10.2f}%")
    print(f"{'胜率':<15} {m1.get('win_rate', 0):>10.1f}% {m2.get('win_rate', 0):>10.1f}%")
    print(f"{'交易次数':<15} {m1.get('total_trades', 0):>10}  {m2.get('total_trades', 0):>10}")
    
    # 打印交易记录
    trades1 = results1.get('trades', [])
    if trades1:
        print(f"\n📋 双均线策略交易记录（最近5笔）:")
        for t in trades1[-5:]:
            print(f"  {t['time']} | {t['action']:4s} | {t['symbol']} | 价格: {t['price']:.2f} | 数量: {t['quantity']}")
    
    trades2 = results2.get('trades', [])
    if trades2:
        print(f"\n📋 RSI+MACD策略交易记录（最近5笔）:")
        for t in trades2[-5:]:
            print(f"  {t['time']} | {t['action']:4s} | {t['symbol']} | 价格: {t['price']:.2f} | 数量: {t['quantity']}")
    
    print("\n✅ 框架测试完成！")


if __name__ == '__main__':
    main()
