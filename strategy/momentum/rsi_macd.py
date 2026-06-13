"""
RSI + MACD 动量策略
===================
RSI 超卖 + MACD 金叉 → 买入
RSI 超买 + MACD 死叉 → 卖出
"""
import pandas as pd
import numpy as np
from typing import Optional, Dict
from loguru import logger

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from strategy.base import Strategy, Signal, SignalType


class RSIMACDStrategy(Strategy):
    """
    RSI + MACD 动量策略
    
    原理：
    - RSI 进入超卖区（<30）后回升 + MACD 柱由负转正 → 买入信号
    - RSI 进入超买区（>70）后回落 + MACD 柱由正转负 → 卖出信号
    - 双重确认减少假信号
    
    参数：
    - rsi_period: RSI 周期（默认14）
    - overbought: 超买线（默认70）
    - oversold: 超卖线（默认30）
    - macd_fast: MACD 快线（默认12）
    - macd_slow: MACD 慢线（默认26）
    - macd_signal: MACD 信号线（默认9）
    """
    
    def __init__(self, params: dict = None):
        default_params = {
            'rsi_period': 14,
            'overbought': 70,
            'oversold': 30,
            'macd_fast': 12,
            'macd_slow': 26,
            'macd_signal': 9,
        }
        if params:
            default_params.update(params)
            
        super().__init__("RSI_MACD", default_params)
        
        self._rsi = None
        self._macd_line = None
        self._macd_signal = None
        self._macd_hist = None
        
    def init(self, data: Dict[str, pd.DataFrame]):
        """预计算指标"""
        for symbol, df in data.items():
            if df.empty:
                continue
                
            close = df['close']
            
            # 计算 RSI
            delta = close.diff()
            gain = (delta.where(delta > 0, 0)).rolling(self.params['rsi_period']).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(self.params['rsi_period']).mean()
            rs = gain / loss
            self._rsi = 100 - (100 / (1 + rs))
            
            # 计算 MACD
            ema_fast = close.ewm(span=self.params['macd_fast']).mean()
            ema_slow = close.ewm(span=self.params['macd_slow']).mean()
            self._macd_line = ema_fast - ema_slow
            self._macd_signal = self._macd_line.ewm(span=self.params['macd_signal']).mean()
            self._macd_hist = self._macd_line - self._macd_signal
            
            self.set_indicator(f'{symbol}_rsi', self._rsi)
            self.set_indicator(f'{symbol}_macd_line', self._macd_line)
            self.set_indicator(f'{symbol}_macd_signal', self._macd_signal)
            self.set_indicator(f'{symbol}_macd_hist', self._macd_hist)
            
            logger.info(f"[RSI_MACD] 指标计算完成: {symbol}")
    
    def on_bar(self, symbol: str, bar: pd.Series, current_time):
        """K线更新"""
        pass
    
    def generate_signals(self, symbol: str, bar: pd.Series, current_time=None) -> Optional[Signal]:
        """生成信号"""
        if self._rsi is None or current_time is None:
            return None
        
        # 用当前时间索引指标
        try:
            idx = self._rsi.index.get_loc(current_time)
            if idx < 1:
                return None
            rsi = self._rsi.iloc[idx]
            prev_rsi = self._rsi.iloc[idx - 1]
            macd_hist = self._macd_hist.iloc[idx]
            prev_macd_hist = self._macd_hist.iloc[idx - 1]
        except KeyError:
            return None
        
        if pd.isna(rsi) or pd.isna(prev_rsi) or pd.isna(macd_hist) or pd.isna(prev_macd_hist):
            return None
        
        price = bar['close']
        
        # 买入信号：RSI 从超卖区回升 + MACD 柱由负转正
        rsi_oversold = prev_rsi < self.params['oversold'] and rsi > prev_rsi
        macd_bullish = prev_macd_hist < 0 and macd_hist > 0
        
        if rsi_oversold and macd_bullish:
            quantity = self._calculate_position_size(price)
            return Signal(
                symbol=symbol,
                signal_type=SignalType.BUY,
                price=price,
                quantity=quantity,
                reason=f"RSI回升({prev_rsi:.1f}→{rsi:.1f}) + MACD转正({macd_hist:.4f})",
                confidence=0.8,
                metadata={'rsi': rsi, 'macd_hist': macd_hist}
            )
        
        # 卖出信号：RSI 从超买区回落 + MACD 柱由正转负
        rsi_overbought = prev_rsi > self.params['overbought'] and rsi < prev_rsi
        macd_bearish = prev_macd_hist > 0 and macd_hist < 0
        
        if rsi_overbought and macd_bearish:
            return Signal(
                symbol=symbol,
                signal_type=SignalType.SELL,
                price=price,
                quantity=self._position,
                reason=f"RSI回落({prev_rsi:.1f}→{rsi:.1f}) + MACD转负({macd_hist:.4f})",
                metadata={'rsi': rsi, 'macd_hist': macd_hist}
            )
        
        return None
    
    def _calculate_position_size(self, price: float) -> int:
        """计算仓位"""
        amount = self._cash * 0.25
        quantity = int(amount / price / 100) * 100
        return max(quantity, 0)
