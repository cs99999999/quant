"""
双均线策略 - 经典趋势跟踪
=========================
快线上穿慢线做多，下穿做空
加 ATR 过滤假信号
"""
import pandas as pd
import numpy as np
from typing import Optional, Dict
from loguru import logger

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from strategy.base import Strategy, Signal, SignalType


class DualMAStrategy(Strategy):
    """
    双均线策略
    
    原理：
    - 快线（短期MA）上穿 慢线（长期MA）→ 买入
    - 快线下穿慢线 → 卖出
    - 用 ATR 过滤低波动期的假信号
    
    参数：
    - fast_period: 快线周期（默认5）
    - slow_period: 慢线周期（默认20）
    - atr_period: ATR周期（默认14）
    - atr_multiplier: ATR过滤倍数（默认2.0）
    """
    
    def __init__(self, params: dict = None):
        default_params = {
            'fast_period': 5,
            'slow_period': 20,
            'atr_period': 14,
            'atr_multiplier': 2.0,
        }
        if params:
            default_params.update(params)
            
        super().__init__("DualMA", default_params)
        
        # 预计算的指标
        self._fast_ma = None
        self._slow_ma = None
        self._atr = None
        self._prev_fast = None
        self._prev_slow = None
        
    def init(self, data: Dict[str, pd.DataFrame]):
        """预计算均线和ATR"""
        for symbol, df in data.items():
            if df.empty:
                continue
                
            # 计算均线
            fast_ma = df['close'].rolling(self.params['fast_period']).mean()
            slow_ma = df['close'].rolling(self.params['slow_period']).mean()
            
            # 计算 ATR
            high = df['high']
            low = df['low']
            close = df['close']
            prev_close = close.shift(1)
            
            tr = pd.concat([
                high - low,
                (high - prev_close).abs(),
                (low - prev_close).abs()
            ], axis=1).max(axis=1)
            
            atr = tr.rolling(self.params['atr_period']).mean()
            
            self._fast_ma = fast_ma
            self._slow_ma = slow_ma
            self._atr = atr
            
            self.set_indicator(f'{symbol}_fast_ma', fast_ma)
            self.set_indicator(f'{symbol}_slow_ma', slow_ma)
            self.set_indicator(f'{symbol}_atr', atr)
            
            logger.info(f"[DualMA] 指标计算完成: {symbol}")
    
    def on_bar(self, symbol: str, bar: pd.Series, current_time):
        """K线更新"""
        if self._fast_ma is None:
            return
            
        # 获取当前值
        fast_ma = self._fast_ma.get(current_time)
        slow_ma = self._slow_ma.get(current_time)
        atr = self._atr.get(current_time)
        
        if fast_ma is None or slow_ma is None or atr is None:
            return
            
        # 保存前一根的值
        self._prev_fast = fast_ma
        self._prev_slow = slow_ma
    
    def generate_signals(self, symbol: str, bar: pd.Series, current_time=None) -> Optional[Signal]:
        """生成信号"""
        if self._fast_ma is None or current_time is None:
            return None
        
        # 用当前时间索引指标
        try:
            fast_ma = self._fast_ma.loc[current_time]
            slow_ma = self._slow_ma.loc[current_time]
            atr = self._atr.loc[current_time]
        except KeyError:
            return None
        
        # 获取前一根的值
        idx = self._fast_ma.index.get_loc(current_time)
        if idx < 1:
            return None
        prev_fast = self._fast_ma.iloc[idx - 1]
        prev_slow = self._slow_ma.iloc[idx - 1]
        
        if pd.isna(fast_ma) or pd.isna(slow_ma) or pd.isna(atr) or pd.isna(prev_fast) or pd.isna(prev_slow):
            return None
        
        price = bar['close']
        
        # ATR 过滤：波动太小不交易
        atr_pct = atr / price
        if atr_pct < 0.005:  # ATR 小于0.5%，市场横盘
            return None
        
        # 金叉：快线从下穿上
        if prev_fast <= prev_slow and fast_ma > slow_ma:
            quantity = self._calculate_position_size(price, atr)
            return Signal(
                symbol=symbol,
                signal_type=SignalType.BUY,
                price=price,
                quantity=quantity,
                reason=f"金叉: MA{self.params['fast_period']}({fast_ma:.2f}) > MA{self.params['slow_period']}({slow_ma:.2f})",
                confidence=min(1.0, atr_pct / 0.02),  # 波动越大信心越高
                metadata={'fast_ma': fast_ma, 'slow_ma': slow_ma, 'atr': atr}
            )
        
        # 死叉：快线从上穿下
        elif prev_fast >= prev_slow and fast_ma < slow_ma:
            return Signal(
                symbol=symbol,
                signal_type=SignalType.SELL,
                price=price,
                quantity=self._position,
                reason=f"死叉: MA{self.params['fast_period']}({fast_ma:.2f}) < MA{self.params['slow_period']}({slow_ma:.2f})",
                metadata={'fast_ma': fast_ma, 'slow_ma': slow_ma, 'atr': atr}
            )
        
        return None
    
    def _calculate_position_size(self, price: float, atr: float) -> int:
        """
        基于 ATR 计算仓位大小
        风险固定为资金的 2%
        """
        if price <= 0:
            return 0
            
        # 基础仓位（资金的 25%）
        base_amount = self._cash * 0.25
        base_quantity = int(base_amount / price / 100) * 100  # 取整到手
        
        # 根据 ATR 调整
        risk_per_share = atr * self.params['atr_multiplier']
        if risk_per_share > 0:
            max_quantity = int((self._cash * 0.02) / risk_per_share / 100) * 100
            quantity = min(base_quantity, max_quantity)
        else:
            quantity = base_quantity
            
        return max(quantity, 0)
