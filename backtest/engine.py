"""
回测引擎 - 事件驱动回测
========================
模拟真实交易环境
"""
from __future__ import annotations
import time
from typing import Dict, List, Optional, Any
from datetime import datetime
import pandas as pd
import numpy as np
from loguru import logger

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.event_bus import EventBus, Event, EventType
from core.logger import log_trade
from strategy.base import Strategy, Signal, SignalType
from backtest.portfolio import Portfolio
from backtest.metrics import calculate_metrics


class BacktestEngine:
    """
    回测引擎
    --------
    事件驱动架构，支持：
    - 多股票并行回测
    - 分钟级/日线回测
    - 真实成本模拟（佣金+印花税+滑点）
    - 仓位管理
    - 绩效分析
    """
    
    def __init__(self, config: dict = None):
        self.config = config or {}
        
        # 交易成本
        self.commission_rate = self.config.get('commission', 0.0003)  # 万三
        self.stamp_tax_rate = self.config.get('stamp_tax', 0.001)     # 千一印花税
        self.slippage_rate = self.config.get('slippage', 0.001)       # 千一滑点
        self.min_commission = 5.0  # 最低佣金5元
        
        # 资金
        self.initial_capital = self.config.get('initial_capital', 1000000)
        
        # 组件
        self.event_bus = EventBus()
        self.portfolio = Portfolio(self.initial_capital)
        self.strategy: Optional[Strategy] = None
        
        # 数据
        self._data: Dict[str, pd.DataFrame] = {}
        self._current_bars: Dict[str, pd.Series] = {}
        
        # 状态
        self._running = False
        self._current_time = None
        self._trades: List[dict] = []
        self._signals_log: List[dict] = []
        self._portfolio_history: List[dict] = []
        
        # 统计
        self._total_bars = 0
        self._total_signals = 0
        self._total_trades = 0
        
    def set_strategy(self, strategy: Strategy):
        """设置策略"""
        self.strategy = strategy
        logger.info(f"策略设置: {strategy.name}")
        
    def set_data(self, data: Dict[str, pd.DataFrame]):
        """
        设置回测数据
        
        Args:
            data: {symbol: DataFrame} 数据集
        """
        self._data = data
        symbols = list(data.keys())
        total_bars = sum(len(df) for df in data.values())
        logger.info(f"数据加载: {len(symbols)} 只股票, 共 {total_bars} 条K线")
        
    def run(self) -> Dict[str, Any]:
        """
        运行回测
        
        Returns:
            回测结果字典
        """
        if not self.strategy:
            raise ValueError("请先设置策略")
        if not self._data:
            raise ValueError("请先设置数据")
            
        start_time = time.time()
        logger.info("=" * 50)
        logger.info("回测开始")
        logger.info(f"策略: {self.strategy.name}")
        logger.info(f"初始资金: {self.initial_capital:,.0f}")
        logger.info(f"股票数量: {len(self._data)}")
        logger.info("=" * 50)
        
        # 初始化策略
        self.strategy.set_cash(self.initial_capital)
        self.strategy.init(self._data)
        
        # 获取所有时间点
        all_times = self._get_all_times()
        self._total_bars = len(all_times)
        
        logger.info(f"回测周期: {all_times[0]} ~ {all_times[-1]}")
        logger.info(f"总K线数: {self._total_bars}")
        
        # 逐K线回测
        for i, current_time in enumerate(all_times):
            self._current_time = current_time
            
            # 获取当前所有股票的K线
            for symbol, df in self._data.items():
                if current_time in df.index:
                    bar = df.loc[current_time]
                    self._current_bars[symbol] = bar
                    
                    # 生成信号
                    signal = self.strategy.generate_signals(symbol, bar, current_time)
                    
                    if signal:
                        self._total_signals += 1
                        self._process_signal(signal, bar)
                        
                    # 更新策略状态
                    self.strategy.on_bar(symbol, bar, current_time)
            
            # 记录组合状态
            market_value = self._calculate_market_value()
            self._portfolio_history.append({
                'time': current_time,
                'cash': self.portfolio.cash,
                'market_value': market_value,
                'total_value': self.portfolio.cash + market_value,
                'positions': dict(self.portfolio.positions),
            })
            
            # 进度
            if (i + 1) % 1000 == 0:
                progress = (i + 1) / self._total_bars * 100
                total_val = self.portfolio.cash + market_value
                pnl = (total_val - self.initial_capital) / self.initial_capital * 100
                logger.info(f"进度: {progress:.1f}% | 总资产: {total_val:,.0f} | 收益: {pnl:+.2f}%")
        
        # 回测结束
        elapsed = time.time() - start_time
        final_value = self.portfolio.cash + self._calculate_market_value()
        
        # 计算绩效
        metrics = calculate_metrics(
            portfolio_history=self._portfolio_history,
            initial_capital=self.initial_capital,
            trades=self._trades,
            benchmark_data=self._data.get(self.config.get('benchmark', '000300'))
        )
        
        # 输出结果
        self._print_results(metrics, final_value, elapsed)
        
        return {
            'metrics': metrics,
            'trades': self._trades,
            'signals_log': self._signals_log,
            'portfolio_history': self._portfolio_history,
            'elapsed_seconds': elapsed,
        }
    
    def _get_all_times(self) -> list:
        """获取所有时间点（去重排序）"""
        all_times = set()
        for df in self._data.values():
            all_times.update(df.index.tolist())
        return sorted(all_times)
    
    def _process_signal(self, signal: Signal, bar: pd.Series):
        """处理交易信号"""
        # 记录信号
        self._signals_log.append({
            'time': self._current_time,
            'symbol': signal.symbol,
            'type': signal.signal_type.name,
            'price': signal.price,
            'quantity': signal.quantity,
            'reason': signal.reason,
        })
        
        # 执行交易
        if signal.signal_type == SignalType.BUY:
            self._execute_buy(signal, bar)
        elif signal.signal_type == SignalType.SELL:
            self._execute_sell(signal, bar)
    
    def _execute_buy(self, signal: Signal, bar: pd.Series):
        """执行买入"""
        price = signal.price * (1 + self.slippage_rate)  # 滑点
        quantity = min(signal.quantity, self._max_buy_quantity(signal.symbol, price))
        
        if quantity <= 0:
            return
            
        # 计算成本
        amount = price * quantity
        commission = max(amount * self.commission_rate, self.min_commission)
        total_cost = amount + commission
        
        # 检查资金
        if total_cost > self.portfolio.cash:
            quantity = int((self.portfolio.cash - self.min_commission) / price / 100) * 100
            if quantity <= 0:
                return
            amount = price * quantity
            commission = max(amount * self.commission_rate, self.min_commission)
            total_cost = amount + commission
        
        # 更新持仓
        self.portfolio.buy(signal.symbol, quantity, price, commission)
        self.strategy.on_trade(signal.symbol, "BUY", price, quantity)
        
        # 记录交易
        trade = {
            'time': self._current_time,
            'symbol': signal.symbol,
            'action': 'BUY',
            'price': price,
            'quantity': quantity,
            'amount': amount,
            'commission': commission,
            'strategy': self.strategy.name,
            'signal': signal.reason,
        }
        self._trades.append(trade)
        self._total_trades += 1
        
        log_trade("买入", signal.symbol, price, quantity, 原因=signal.reason)
    
    def _execute_sell(self, signal: Signal, bar: pd.Series):
        """执行卖出"""
        current_pos = self.portfolio.get_position(signal.symbol)
        if current_pos <= 0:
            return
            
        quantity = min(signal.quantity, current_pos)
        price = signal.price * (1 - self.slippage_rate)  # 滑点
        
        # 计算成本
        amount = price * quantity
        commission = max(amount * self.commission_rate, self.min_commission)
        stamp_tax = amount * self.stamp_tax_rate  # 印花税
        total_fee = commission + stamp_tax
        
        # 更新持仓
        self.portfolio.sell(signal.symbol, quantity, price, commission + stamp_tax)
        self.strategy.on_trade(signal.symbol, "SELL", price, quantity)
        
        # 记录交易
        trade = {
            'time': self._current_time,
            'symbol': signal.symbol,
            'action': 'SELL',
            'price': price,
            'quantity': quantity,
            'amount': amount,
            'commission': commission + stamp_tax,
            'strategy': self.strategy.name,
            'signal': signal.reason,
        }
        self._trades.append(trade)
        self._total_trades += 1
        
        log_trade("卖出", signal.symbol, price, quantity, 原因=signal.reason)
    
    def _max_buy_quantity(self, symbol: str, price: float) -> int:
        """最大可买数量"""
        # 限制单票仓位不超过25%
        max_amount = self.portfolio.total_value * 0.25
        max_cash_amount = self.portfolio.cash - self.min_commission
        target_amount = min(max_amount, max_cash_amount)
        
        if target_amount <= 0:
            return 0
            
        quantity = int(target_amount / price / 100) * 100
        return max(quantity, 0)
    
    def _calculate_market_value(self) -> float:
        """计算持仓市值"""
        total = 0
        for symbol, pos in self.portfolio.positions.items():
            if symbol in self._current_bars:
                price = self._current_bars[symbol]['close']
                total += pos['quantity'] * price
        return total
    
    def _print_results(self, metrics: dict, final_value: float, elapsed: float):
        """打印回测结果"""
        total_return = (final_value - self.initial_capital) / self.initial_capital * 100
        
        logger.info("=" * 50)
        logger.info("回测完成!")
        logger.info(f"耗时: {elapsed:.2f}秒")
        logger.info(f"初始资金: {self.initial_capital:,.0f}")
        logger.info(f"最终资产: {final_value:,.0f}")
        logger.info(f"总收益: {total_return:+.2f}%")
        logger.info(f"年化收益: {metrics.get('annual_return', 0):+.2f}%")
        logger.info(f"夏普比率: {metrics.get('sharpe_ratio', 0):.2f}")
        logger.info(f"最大回撤: {metrics.get('max_drawdown', 0):.2f}%")
        logger.info(f"胜率: {metrics.get('win_rate', 0):.1f}%")
        logger.info(f"交易次数: {self._total_trades}")
        logger.info("=" * 50)
