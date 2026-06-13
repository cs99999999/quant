"""
ETF 轮动策略
============
选N天涨幅最大的ETF等权买入
定期调仓
"""
import pandas as pd
import numpy as np
from typing import Optional, Dict
from loguru import logger

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from strategy.base import Strategy, Signal, SignalType


class ETFRotationStrategy(Strategy):
    """
    ETF 动量轮动策略
    
    原理：
    - 计算 ETF 池中每个 ETF 过去 N 天的涨幅
    - 选出涨幅最大的 Top K 个
    - 等权买入，定期调仓
    
    参数：
    - etf_pool: ETF 代码列表
    - lookback_days: 回看天数（默认20）
    - top_n: 持仓数量（默认3）
    - rebalance_days: 调仓周期（默认5天）
    """
    
    def __init__(self, params: dict = None):
        default_params = {
            'etf_pool': [
                "510500", "515050", "513120", "159865", "513100",
                "159770", "159995", "512660", "159742", "516010"
            ],
            'lookback_days': 20,
            'top_n': 3,
            'rebalance_days': 5,
        }
        if params:
            default_params.update(params)
            
        super().__init__("ETFRotation", default_params)
        
        # 状态
        self._current_holdings: Dict[str, float] = {}  # {symbol: weight}
        self._days_since_rebalance = 0
        self._performance_cache: Dict[str, pd.Series] = {}
        
    def init(self, data: Dict[str, pd.DataFrame]):
        """初始化 - 预计算动量"""
        for symbol in self.params['etf_pool']:
            if symbol not in data or data[symbol].empty:
                continue
                
            df = data[symbol]
            # 计算过去N天涨幅
            lookback = self.params['lookback_days']
            momentum = df['close'].pct_change(lookback)
            self._performance_cache[symbol] = momentum
            
            self.set_indicator(f'{symbol}_momentum', momentum)
            
        logger.info(f"[ETFRotation] 动量指标计算完成，ETF池: {len(self.params['etf_pool'])} 个")
    
    def on_bar(self, symbol: str, bar: pd.Series, current_time):
        """K线更新"""
        self._days_since_rebalance += 1
    
    def generate_signals(self, symbol: str, bar: pd.Series, current_time=None) -> Optional[Signal]:
        """生成信号（仅在调仓日触发）"""
        # 只在调仓日处理
        if self._days_since_rebalance < self.params['rebalance_days']:
            return None
            
        # 获取所有ETF的当前动量
        momentum_scores = {}
        for etf in self.params['etf_pool']:
            if etf in self._performance_cache:
                series = self._performance_cache[etf]
                if len(series) > 0 and not pd.isna(series.iloc[-1]):
                    momentum_scores[etf] = series.iloc[-1]
        
        if not momentum_scores:
            return None
            
        # 排序选Top N
        sorted_etfs = sorted(momentum_scores.items(), key=lambda x: x[1], reverse=True)
        top_etfs = [etf for etf, _ in sorted_etfs[:self.params['top_n']]]
        
        # 生成调仓信号（对每个ETF）
        if symbol in top_etfs:
            # 应该持有
            weight = 1.0 / self.params['top_n']
            if symbol not in self._current_holdings or self._current_holdings.get(symbol, 0) < weight * 0.8:
                # 需要加仓
                quantity = self._calculate_quantity(symbol, bar['close'], weight)
                if quantity > 0:
                    return Signal(
                        symbol=symbol,
                        signal_type=SignalType.BUY,
                        price=bar['close'],
                        quantity=quantity,
                        reason=f"动量排名Top{self.params['top_n']}: {momentum_scores[symbol]:.2%}",
                        metadata={'momentum': momentum_scores[symbol], 'target_weight': weight}
                    )
        elif symbol in self._current_holdings:
            # 不在Top N，应该清仓
            return Signal(
                symbol=symbol,
                signal_type=SignalType.SELL,
                price=bar['close'],
                quantity=self._position,
                reason=f"动量排名落后: {momentum_scores.get(symbol, 0):.2%}",
                metadata={'momentum': momentum_scores.get(symbol, 0)}
            )
        
        # 调仓日结束后重置计数
        if symbol == self.params['etf_pool'][0]:  # 只重置一次
            self._days_since_rebalance = 0
            self._current_holdings = {etf: 1.0/self.params['top_n'] for etf in top_etfs}
            
        return None
    
    def _calculate_quantity(self, symbol: str, price: float, target_weight: float) -> int:
        """计算目标数量"""
        if price <= 0:
            return 0
            
        target_amount = self._cash * target_weight
        quantity = int(target_amount / price / 100) * 100
        return max(quantity, 0)
    
    def on_trade(self, symbol: str, action: str, price: float, quantity: int):
        """更新持仓"""
        super().on_trade(symbol, action, price, quantity)
        
        if action == "BUY":
            self._current_holdings[symbol] = quantity * price / (self._cash + quantity * price)
        elif action == "SELL":
            self._current_holdings.pop(symbol, None)
