#!/usr/bin/env python3
"""
完整回测 + 可视化报告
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
from strategy.rotation.etf_rotation import ETFRotationStrategy
from monitor.dashboard import Dashboard


def generate_mock_data(symbol: str, days: int = 500, seed: int = 42) -> pd.DataFrame:
    """生成模拟股票数据"""
    np.random.seed(seed + hash(symbol) % 10000)
    
    dates = pd.date_range(end=datetime.now(), periods=days, freq='B')
    
    # 模拟有趋势的价格走势
    returns = np.random.normal(0.0003, 0.018, days)
    # 加入趋势成分
    trend = np.sin(np.linspace(0, 4 * np.pi, days)) * 0.002
    returns += trend
    
    price = 10.0
    prices = [price]
    for r in returns[1:]:
        price *= (1 + r)
        prices.append(price)
    
    prices = np.array(prices)
    high = prices * (1 + np.abs(np.random.normal(0, 0.008, days)))
    low = prices * (1 - np.abs(np.random.normal(0, 0.008, days)))
    open_price = prices * (1 + np.random.normal(0, 0.004, days))
    volume = np.random.randint(50000, 3000000, days).astype(float)
    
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
    print("🚀 量化框架 - 完整回测 + 可视化报告")
    print("=" * 60)
    
    # 1. 生成数据
    symbols = ['000001', '600036', '601318']
    data = {}
    for sym in symbols:
        data[sym] = generate_mock_data(sym, days=600)
        print(f"  {sym}: {len(data[sym])} 条K线")
    
    # 2. 运行双均线策略
    print("\n📊 运行双均线趋势策略...")
    engine = TradingEngine()
    strategy = DualMAStrategy({'fast_period': 5, 'slow_period': 20})
    engine.set_strategy(strategy)
    results = engine.run_backtest(data)
    
    # 3. 生成可视化报告
    print("\n📈 生成可视化报告...")
    dashboard = Dashboard(output_dir="./output")
    report_dir = dashboard.generate_report(
        results=results,
        strategy_name="DualMA",
        save_html=True
    )
    
    # 4. 输出摘要
    metrics = results.get('metrics', {})
    trades = results.get('trades', [])
    
    print(f"\n{'='*60}")
    print(f"✅ 报告生成完成!")
    print(f"{'='*60}")
    print(f"📁 报告目录: {report_dir}")
    print(f"🌐 打开报告: file://{report_dir}/report.html")
    print(f"\n📊 绩效摘要:")
    print(f"  总收益:   {metrics.get('total_return', 0):+.2f}%")
    print(f"  年化收益: {metrics.get('annual_return', 0):+.2f}%")
    print(f"  夏普比率: {metrics.get('sharpe_ratio', 0):.2f}")
    print(f"  最大回撤: {metrics.get('max_drawdown', 0):.2f}%")
    print(f"  胜率:     {metrics.get('win_rate', 0):.1f}%")
    print(f"  交易次数: {len(trades)}")
    print(f"\n📋 图表文件:")
    for f in Path(report_dir).glob("*.png"):
        print(f"  - {f.name}")
    print(f"  - report.html")
    

if __name__ == '__main__':
    main()
