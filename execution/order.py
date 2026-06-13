"""
订单管理
========
"""
from enum import Enum, auto
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


class OrderStatus(Enum):
    """订单状态"""
    PENDING = auto()      # 待提交
    SUBMITTED = auto()    # 已提交
    PARTIAL = auto()      # 部分成交
    FILLED = auto()       # 全部成交
    CANCELLED = auto()    # 已撤单
    REJECTED = auto()     # 被拒绝
    FAILED = auto()       # 失败


class OrderType(Enum):
    """订单类型"""
    LIMIT = auto()    # 限价单
    MARKET = auto()   # 市价单


class OrderSide(Enum):
    """买卖方向"""
    BUY = auto()
    SELL = auto()


@dataclass
class Order:
    """
    订单对象
    """
    order_id: str = ""
    symbol: str = ""
    side: OrderSide = OrderSide.BUY
    order_type: OrderType = OrderType.LIMIT
    price: float = 0.0
    quantity: int = 0
    filled_quantity: int = 0
    filled_price: float = 0.0
    status: OrderStatus = OrderStatus.PENDING
    commission: float = 0.0
    
    # 时间
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    filled_at: Optional[datetime] = None
    
    # 扩展信息
    strategy: str = ""
    signal_reason: str = ""
    error_msg: str = ""
    
    @property
    def remaining_quantity(self) -> int:
        """剩余未成交数量"""
        return self.quantity - self.filled_quantity
    
    @property
    def is_active(self) -> bool:
        """是否活跃（可撤单）"""
        return self.status in [OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.PARTIAL]
    
    @property
    def is_done(self) -> bool:
        """是否已完成"""
        return self.status in [OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED, OrderStatus.FAILED]
    
    @property
    def amount(self) -> float:
        """成交金额"""
        return self.filled_price * self.filled_quantity
    
    def __repr__(self):
        return (f"Order({self.side.name} {self.symbol} "
                f"@ {self.price:.2f} x {self.quantity} "
                f"[{self.status.name}])")
