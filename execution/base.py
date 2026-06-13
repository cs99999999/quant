"""
交易执行基类
============
"""
from abc import ABC, abstractmethod
from typing import Optional, List
from .order import Order


class ExecutionEngine(ABC):
    """
    交易执行引擎基类
    """
    
    @abstractmethod
    def connect(self, **kwargs) -> bool:
        """连接券商"""
        pass
    
    @abstractmethod
    def disconnect(self):
        """断开连接"""
        pass
    
    @abstractmethod
    def buy(
        self, 
        symbol: str, 
        price: float, 
        quantity: int
    ) -> Optional[Order]:
        """
        买入
        
        Args:
            symbol: 股票代码
            price: 价格
            quantity: 数量（手）
            
        Returns:
            Order 对象
        """
        pass
    
    @abstractmethod
    def sell(
        self, 
        symbol: str, 
        price: float, 
        quantity: int
    ) -> Optional[Order]:
        """
        卖出
        """
        pass
    
    @abstractmethod
    def cancel_order(self, order_id: str) -> bool:
        """撤单"""
        pass
    
    @abstractmethod
    def get_positions(self) -> List[dict]:
        """获取持仓"""
        pass
    
    @abstractmethod
    def get_balance(self) -> dict:
        """获取资金"""
        pass
    
    @abstractmethod
    def get_pending_orders(self) -> List[Order]:
        """获取挂单"""
        pass
    
    def is_connected(self) -> bool:
        """是否已连接"""
        return False
