"""
风控引擎 - 交易前/后风控
========================
"""
from __future__ import annotations
from typing import Optional, Dict
from datetime import datetime, date
from loguru import logger

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from strategy.base import Signal, SignalType


class RiskManager:
    """
    风控管理器
    
    职责：
    1. 交易前检查（仓位限制、资金检查）
    2. 止损止盈监控
    3. 熔断机制
    4. 风控报告
    """
    
    def __init__(self, config: dict = None):
        self.config = config or {}
        
        # 仓位限制
        pos_config = self.config.get('position', {})
        self.max_single_pct = pos_config.get('max_single_pct', 0.25)    # 单票最大25%
        self.max_total_pct = pos_config.get('max_total_pct', 0.80)      # 总仓位最大80%
        self.min_cash_pct = pos_config.get('min_cash_pct', 0.10)        # 最低现金10%
        
        # 止损止盈
        sl_config = self.config.get('stoploss', {})
        self.stoploss_enabled = sl_config.get('enabled', True)
        self.stoploss_type = sl_config.get('type', 'atr')  # fixed | atr | trailing
        self.fixed_stoploss_pct = sl_config.get('fixed_pct', 0.05)
        self.atr_multiplier = sl_config.get('atr_multiplier', 2.0)
        self.trailing_pct = sl_config.get('trailing_pct', 0.03)
        self.take_profit_pct = sl_config.get('take_profit_pct', 0.15)
        
        # 熔断
        cb_config = self.config.get('circuit_breaker', {})
        self.daily_loss_limit = cb_config.get('daily_loss_limit', 0.03)
        self.weekly_loss_limit = cb_config.get('weekly_loss_limit', 0.05)
        self.max_drawdown = cb_config.get('max_drawdown', 0.10)
        
        # 状态
        self._daily_pnl = 0.0
        self._weekly_pnl = 0.0
        self._peak_value = 0.0
        self._trailing_highs: Dict[str, float] = {}  # {symbol: highest_price}
        self._today = date.today()
        
    def check_signal(
        self, 
        signal: Signal, 
        portfolio_value: float, 
        cash: float,
        current_positions: Dict[str, dict]
    ) -> tuple[bool, str]:
        """
        交易前风控检查
        
        Args:
            signal: 交易信号
            portfolio_value: 组合总市值
            cash: 可用资金
            current_positions: 当前持仓
            
        Returns:
            (是否通过, 原因)
        """
        # 检查熔断
        if self._is_circuit_breaked():
            return False, "熔断中：今日亏损超限"
        
        # 检查最大回撤
        if self._peak_value > 0:
            current_drawdown = (self._peak_value - portfolio_value) / self._peak_value
            if current_drawdown >= self.max_drawdown:
                return False, f"最大回撤超限: {current_drawdown:.2%}"
        
        # 更新峰值
        if portfolio_value > self._peak_value:
            self._peak_value = portfolio_value
        
        if signal.signal_type == SignalType.BUY:
            return self._check_buy(signal, portfolio_value, cash, current_positions)
        elif signal.signal_type == SignalType.SELL:
            return self._check_sell(signal, current_positions)
        
        return True, "通过"
    
    def _check_buy(
        self, 
        signal: Signal, 
        portfolio_value: float, 
        cash: float,
        current_positions: Dict[str, dict]
    ) -> tuple[bool, str]:
        """买入检查"""
        # 1. 资金检查
        required_amount = signal.price * signal.quantity
        if required_amount > cash * 0.95:  # 留5%缓冲
            return False, f"资金不足: 需要 {required_amount:,.0f}，可用 {cash:,.0f}"
        
        # 2. 单票仓位检查
        current_value = current_positions.get(signal.symbol, {}).get('market_value', 0)
        new_value = current_value + required_amount
        if new_value / portfolio_value > self.max_single_pct:
            return False, f"单票仓位超限: {new_value/portfolio_value:.1%} > {self.max_single_pct:.1%}"
        
        # 3. 总仓位检查
        total_position_value = sum(p.get('market_value', 0) for p in current_positions.values())
        new_total = total_position_value + required_amount
        if new_total / portfolio_value > self.max_total_pct:
            return False, f"总仓位超限: {new_total/portfolio_value:.1%} > {self.max_total_pct:.1%}"
        
        # 4. 最低现金检查
        remaining_cash = cash - required_amount
        if remaining_cash / portfolio_value < self.min_cash_pct:
            return False, f"现金不足: 剩余 {remaining_cash/portfolio_value:.1%} < {self.min_cash_pct:.1%}"
        
        return True, "通过"
    
    def _check_sell(
        self, 
        signal: Signal,
        current_positions: Dict[str, dict]
    ) -> tuple[bool, str]:
        """卖出检查"""
        # 卖出一般不拦截
        return True, "通过"
    
    def check_stoploss(
        self, 
        symbol: str, 
        current_price: float, 
        avg_cost: float,
        atr: float = 0
    ) -> Optional[SignalType]:
        """
        止损止盈检查
        
        Args:
            symbol: 股票代码
            current_price: 当前价格
            avg_cost: 平均成本
            atr: ATR值（ATR止损用）
            
        Returns:
            None=不触发, SignalType.SELL=触发止损
        """
        if not self.stoploss_enabled:
            return None
        
        pnl_pct = (current_price - avg_cost) / avg_cost
        
        # 止损检查
        if self.stoploss_type == 'fixed':
            if pnl_pct <= -self.fixed_stoploss_pct:
                logger.warning(f"🔴 固定止损触发: {symbol} | 亏损 {pnl_pct:.2%}")
                return SignalType.SELL
                
        elif self.stoploss_type == 'atr' and atr > 0:
            stoploss_price = avg_cost - atr * self.atr_multiplier
            if current_price <= stoploss_price:
                logger.warning(f"🔴 ATR止损触发: {symbol} | 价格 {current_price:.2f} < 止损 {stoploss_price:.2f}")
                return SignalType.SELL
                
        elif self.stoploss_type == 'trailing':
            # 更新最高价
            if symbol not in self._trailing_highs or current_price > self._trailing_highs[symbol]:
                self._trailing_highs[symbol] = current_price
            
            trailing_stop = self._trailing_highs[symbol] * (1 - self.trailing_pct)
            if current_price <= trailing_stop:
                logger.warning(f"🔴 移动止损触发: {symbol} | 价格 {current_price:.2f} < 止损 {trailing_stop:.2f}")
                return SignalType.SELL
        
        # 止盈检查
        if pnl_pct >= self.take_profit_pct:
            logger.info(f"🟢 止盈触发: {symbol} | 盈利 {pnl_pct:.2%}")
            return SignalType.SELL
        
        return None
    
    def update_daily_pnl(self, pnl: float):
        """更新当日盈亏"""
        today = date.today()
        if today != self._today:
            # 新的一天，重置
            self._daily_pnl = 0
            self._today = today
            
        self._daily_pnl += pnl
    
    def _is_circuit_breaked(self) -> bool:
        """检查是否触发熔断"""
        if self._peak_value > 0:
            daily_pnl_pct = self._daily_pnl / self._peak_value
            if daily_pnl_pct <= -self.daily_loss_limit:
                return True
        return False
    
    def get_risk_status(self) -> dict:
        """获取风控状态"""
        return {
            'daily_pnl': self._daily_pnl,
            'peak_value': self._peak_value,
            'drawdown': (self._peak_value - self._peak_value) / self._peak_value if self._peak_value > 0 else 0,
            'circuit_breaked': self._is_circuit_breaked(),
        }
    
    def reset(self):
        """重置（每日开盘时调用）"""
        self._daily_pnl = 0
        self._trailing_highs.clear()
        logger.info("风控状态已重置")
