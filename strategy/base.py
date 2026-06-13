"""
策略基类 - 所有策略的抽象接口
==============================
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from enum import Enum, auto
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import pandas as pd
from loguru import logger


class SignalType(Enum):
    """信号类型"""
    BUY = auto()       # 买入
    SELL = auto()      # 卖出
    HOLD = auto()      # 持有
    CLOSE = auto()     # 平仓


@dataclass
class Signal:
    """交易信号"""
    symbol: str
    signal_type: SignalType
    price: float
    quantity: int = 0
    reason: str = ""
    confidence: float = 1.0  # 信号置信度 0-1
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __repr__(self):
        return f"Signal({self.signal_type.name} {self.symbol} @ {self.price:.2f} x {self.quantity})"


class Strategy(ABC):
    """
    策略基类
    --------
    所有策略必须继承此类并实现：
    - init(): 初始化
    - on_bar(): K线更新时调用
    - on_tick(): Tick更新时调用（可选）
    - generate_signals(): 生成交易信号
    """
    
    def __init__(self, name: str, params: Dict[str, Any] = None):
        self.name = name
        self.params = params or {}
        self.enabled = True
        
        # 策略状态
        self._position = 0  # 当前持仓
        self._cash = 0      # 可用资金
        self._signals: List[Signal] = []
        self._indicators: Dict[str, pd.Series] = {}
        
        # 数据缓存
        self._data: Dict[str, pd.DataFrame] = {}
        
        logger.info(f"策略初始化: {name} | 参数: {self.params}")
        
    @abstractmethod
    def init(self, data: Dict[str, pd.DataFrame]):
        """
        策略初始化
        在回测开始前调用，用于预计算指标
        
        Args:
            data: {symbol: DataFrame} 历史数据
        """
        pass
    
    @abstractmethod
    def on_bar(self, symbol: str, bar: pd.Series, current_time: Any):
        """
        K线更新回调
        
        Args:
            symbol: 股票代码
            bar: 当前K线数据 (open, high, low, close, volume)
            current_time: 当前时间
        """
        pass
    
    def on_tick(self, symbol: str, tick: Dict):
        """
        Tick更新回调（可选）
        实盘时调用
        """
        pass
    
    @abstractmethod
    def generate_signals(self, symbol: str, bar: pd.Series, current_time=None) -> Optional[Signal]:
        """
        生成交易信号
        
        Args:
            symbol: 股票代码
            bar: 当前K线
            current_time: 当前时间（用于索引指标）
            
        Returns:
            Signal or None
        """
        pass
    
    def on_trade(self, symbol: str, action: str, price: float, quantity: int):
        """
        成交回调
        用于更新策略内部状态
        """
        if action == "BUY":
            self._position += quantity
            self._cash -= price * quantity
        elif action == "SELL":
            self._position -= quantity
            self._cash += price * quantity
            
        logger.debug(f"[{self.name}] 成交: {action} {symbol} @ {price:.2f} x {quantity}")
    
    def set_position(self, position: int):
        """设置当前持仓"""
        self._position = position
        
    def set_cash(self, cash: float):
        """设置可用资金"""
        self._cash = cash
    
    def get_indicator(self, name: str) -> Optional[pd.Series]:
        """获取指标数据"""
        return self._indicators.get(name)
    
    def set_indicator(self, name: str, values: pd.Series):
        """存储指标数据"""
        self._indicators[name] = values
        
    def get_param(self, key: str, default: Any = None) -> Any:
        """获取参数"""
        return self.params.get(key, default)
    
    def info(self, msg: str):
        """策略日志"""
        logger.info(f"[{self.name}] {msg}")
    
    def debug(self, msg: str):
        logger.debug(f"[{self.name}] {msg}")
