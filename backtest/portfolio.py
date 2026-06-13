"""
组合管理 - 持仓/资金/盈亏跟踪
==============================
"""
from __future__ import annotations
from typing import Dict, Optional
from dataclasses import dataclass
from loguru import logger


@dataclass
class Position:
    """持仓"""
    symbol: str
    quantity: int = 0
    avg_cost: float = 0.0
    market_value: float = 0.0
    unrealized_pnl: float = 0.0
    
    @property
    def cost_amount(self) -> float:
        return self.quantity * self.avg_cost


class Portfolio:
    """
    组合管理
    --------
    - 现金管理
    - 持仓跟踪
    - 盈亏计算
    - 交易记录
    """
    
    def __init__(self, initial_cash: float = 1000000):
        self.initial_cash = initial_cash
        self.cash = initial_cash
        self.positions: Dict[str, dict] = {}  # {symbol: {quantity, avg_cost, ...}}
        
        # 统计
        self.total_commission = 0
        self.total_tax = 0
        self.realized_pnl = 0
        
        logger.info(f"组合初始化: 资金 {initial_cash:,.0f}")
    
    def buy(self, symbol: str, quantity: int, price: float, commission: float = 0):
        """
        买入
        
        Args:
            symbol: 股票代码
            quantity: 数量
            price: 价格
            commission: 手续费
        """
        if symbol in self.positions:
            # 加仓 - 更新均价
            pos = self.positions[symbol]
            total_cost = pos['avg_cost'] * pos['quantity'] + price * quantity
            total_quantity = pos['quantity'] + quantity
            pos['avg_cost'] = total_cost / total_quantity if total_quantity > 0 else 0
            pos['quantity'] = total_quantity
        else:
            # 新建仓位
            self.positions[symbol] = {
                'quantity': quantity,
                'avg_cost': price,
            }
        
        # 扣减资金
        self.cash -= price * quantity + commission
        self.total_commission += commission
        
        logger.debug(f"买入 {symbol}: {quantity}股 @ {price:.2f} | 手续费: {commission:.2f}")
    
    def sell(self, symbol: str, quantity: int, price: float, cost: float = 0):
        """
        卖出
        
        Args:
            symbol: 股票代码
            quantity: 数量
            price: 价格
            cost: 总费用（佣金+印花税）
        """
        if symbol not in self.positions:
            return
            
        pos = self.positions[symbol]
        
        # 计算已实现盈亏
        pnl = (price - pos['avg_cost']) * quantity - cost
        self.realized_pnl += pnl
        
        # 更新持仓
        pos['quantity'] -= quantity
        if pos['quantity'] <= 0:
            del self.positions[symbol]
        
        # 增加资金
        self.cash += price * quantity - cost
        self.total_commission += cost
        
        logger.debug(f"卖出 {symbol}: {quantity}股 @ {price:.2f} | 盈亏: {pnl:+.2f}")
    
    def get_position(self, symbol: str) -> int:
        """获取持仓数量"""
        if symbol in self.positions:
            return self.positions[symbol]['quantity']
        return 0
    
    def get_position_value(self, symbol: str, current_price: float) -> float:
        """获取持仓市值"""
        pos = self.positions.get(symbol)
        if pos:
            return pos['quantity'] * current_price
        return 0
    
    @property
    def total_value(self) -> float:
        """总资产（现金 + 持仓市值的估计）"""
        return self.cash
    
    @property
    def position_count(self) -> int:
        """持仓数量"""
        return len(self.positions)
    
    @property
    def total_return(self) -> float:
        """总收益率"""
        return (self.cash + self._total_position_value() - self.initial_cash) / self.initial_cash
    
    def _total_position_value(self) -> float:
        """所有持仓的成本总和（无市价时用成本估算）"""
        return sum(pos['quantity'] * pos['avg_cost'] for pos in self.positions.values())
    
    def get_summary(self) -> dict:
        """获取组合摘要"""
        return {
            'cash': self.cash,
            'initial_cash': self.initial_cash,
            'position_count': self.position_count,
            'positions': dict(self.positions),
            'total_commission': self.total_commission,
            'total_tax': self.total_tax,
            'realized_pnl': self.realized_pnl,
        }
