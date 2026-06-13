"""
华泰证券 - 交易执行适配器
=========================
基于 easytrader 的华泰实盘/模拟盘接口
"""
from __future__ import annotations
import time
import uuid
from typing import Optional, List
from datetime import datetime
from loguru import logger

from .base import ExecutionEngine
from .order import Order, OrderStatus, OrderType, OrderSide


class HuataiExecution(ExecutionEngine):
    """
    华泰证券交易执行
    
    支持模式：
    1. 模拟盘（推荐先用这个验证）
    2. 实盘（需要同花顺客户端）
    
    使用前提：
    - 安装同花顺客户端
    - 开通华泰证券账户
    - 安装 easytrader: pip install easytrader
    """
    
    def __init__(self, config: dict = None):
        self.config = config or {}
        self._client = None
        self._connected = False
        
        # 账户配置
        self.account = self.config.get('account', '')
        self.password = self.config.get('password', '')
        self.comm_password = self.config.get('comm_password', '')
        
        # easytrader 配置
        self.exe_path = self.config.get('exe_path', '')
        self.client_type = self.config.get('client', 'ths')  # ths = 同花顺
        
        # 订单簿
        self._orders: dict = {}  # {order_id: Order}
        
    def connect(self, **kwargs) -> bool:
        """
        连接华泰客户端
        
        Returns:
            是否连接成功
        """
        try:
            import easytrader
            import easytrader.confirm
            # 禁用自动确认弹窗
            easytrader.confirm.FUNC = lambda x: True
            
            logger.info("正在连接同花顺客户端...")
            
            # 创建客户端
            if self.client_type == 'ths':
                self._client = easytrader.use('ths')
            else:
                self._client = easytrader.use('ths')
            
            # 准备客户端
            if self.exe_path:
                self._client.prepare(self.exe_path)
            else:
                self._client.prepare()
            
            # 登录
            if self.account:
                self._client.login(self.account, self.password, self.comm_password)
                logger.info(f"华泰账户登录成功: {self.account[:4]}****")
            else:
                logger.warning("未配置账号，仅连接客户端")
            
            self._connected = True
            logger.info("✅ 华泰客户端连接成功")
            return True
            
        except ImportError:
            logger.error("请安装 easytrader: pip install easytrader")
            return False
        except Exception as e:
            logger.error(f"连接华泰客户端失败: {e}")
            return False
    
    def disconnect(self):
        """断开连接"""
        self._client = None
        self._connected = False
        logger.info("已断开华泰客户端")
    
    def is_connected(self) -> bool:
        """是否已连接"""
        return self._connected and self._client is not None
    
    def buy(
        self, 
        symbol: str, 
        price: float, 
        quantity: int
    ) -> Optional[Order]:
        """
        买入股票
        
        Args:
            symbol: 股票代码（6位数字）
            price: 买入价格
            quantity: 买入数量（手，必须是100的整数倍）
            
        Returns:
            Order 对象
        """
        if not self.is_connected():
            logger.error("未连接客户端")
            return None
        
        # 数量校验
        if quantity <= 0 or quantity % 100 != 0:
            logger.error(f"无效数量: {quantity}，必须是100的整数倍")
            return None
        
        # 创建订单
        order = Order(
            order_id=str(uuid.uuid4())[:8],
            symbol=symbol,
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            price=price,
            quantity=quantity,
            status=OrderStatus.PENDING,
        )
        
        try:
            logger.info(f"📤 下单买入: {symbol} @ {price:.2f} x {quantity}")
            
            # 调用 easytrader 下单
            result = self._client.buy(
                symbol=symbol,
                price=price,
                amount=quantity
            )
            
            if result:
                order.status = OrderStatus.SUBMITTED
                order.order_id = str(result)
                self._orders[order.order_id] = order
                logger.info(f"✅ 买入委托已提交: {order}")
            else:
                order.status = OrderStatus.REJECTED
                order.error_msg = "下单返回为空"
                logger.error(f"❌ 买入委托失败: {order}")
                
        except Exception as e:
            order.status = OrderStatus.FAILED
            order.error_msg = str(e)
            logger.error(f"❌ 买入异常: {e}")
        
        order.updated_at = datetime.now()
        return order
    
    def sell(
        self, 
        symbol: str, 
        price: float, 
        quantity: int
    ) -> Optional[Order]:
        """
        卖出股票
        """
        if not self.is_connected():
            logger.error("未连接客户端")
            return None
        
        order = Order(
            order_id=str(uuid.uuid4())[:8],
            symbol=symbol,
            side=OrderSide.SELL,
            order_type=OrderType.LIMIT,
            price=price,
            quantity=quantity,
            status=OrderStatus.PENDING,
        )
        
        try:
            logger.info(f"📤 下单卖出: {symbol} @ {price:.2f} x {quantity}")
            
            result = self._client.sell(
                symbol=symbol,
                price=price,
                amount=quantity
            )
            
            if result:
                order.status = OrderStatus.SUBMITTED
                order.order_id = str(result)
                self._orders[order.order_id] = order
                logger.info(f"✅ 卖出委托已提交: {order}")
            else:
                order.status = OrderStatus.REJECTED
                order.error_msg = "下单返回为空"
                logger.error(f"❌ 卖出委托失败: {order}")
                
        except Exception as e:
            order.status = OrderStatus.FAILED
            order.error_msg = str(e)
            logger.error(f"❌ 卖出异常: {e}")
        
        order.updated_at = datetime.now()
        return order
    
    def cancel_order(self, order_id: str) -> bool:
        """撤单"""
        if not self.is_connected():
            return False
            
        try:
            logger.info(f"📤 撤单: {order_id}")
            result = self._client.cancel_entrust(order_id)
            
            if result and order_id in self._orders:
                self._orders[order_id].status = OrderStatus.CANCELLED
                self._orders[order_id].updated_at = datetime.now()
                logger.info(f"✅ 撤单成功: {order_id}")
                return True
            else:
                logger.warning(f"撤单可能失败: {order_id}")
                return False
                
        except Exception as e:
            logger.error(f"撤单异常: {e}")
            return False
    
    def get_positions(self) -> List[dict]:
        """
        获取当前持仓
        
        Returns:
            [{'symbol': str, 'quantity': int, 'available': int, 'cost_price': float, 'market_value': float, 'pnl': float}]
        """
        if not self.is_connected():
            return []
            
        try:
            positions = self._client.position
            result = []
            
            for pos in positions:
                result.append({
                    'symbol': pos.get('证券代码', ''),
                    'name': pos.get('证券名称', ''),
                    'quantity': int(pos.get('股票余额', 0)),
                    'available': int(pos.get('可用余额', 0)),
                    'cost_price': float(pos.get('成本价', 0)),
                    'current_price': float(pos.get('现价', 0)),
                    'market_value': float(pos.get('市值', 0)),
                    'pnl': float(pos.get('盈亏', 0)),
                    'pnl_pct': float(pos.get('盈亏比例', 0)),
                })
                
            logger.debug(f"持仓: {len(result)} 只")
            return result
            
        except Exception as e:
            logger.error(f"获取持仓失败: {e}")
            return []
    
    def get_balance(self) -> dict:
        """
        获取资金信息
        
        Returns:
            {'total': float, 'available': float, 'frozen': float}
        """
        if not self.is_connected():
            return {}
            
        try:
            balance = self._client.balance
            result = {
                'total': float(balance.get('总资产', 0)),
                'available': float(balance.get('可用金额', 0)),
                'frozen': float(balance.get('冻结金额', 0)),
                'market_value': float(balance.get('市值', 0)),
            }
            logger.debug(f"资金: {result}")
            return result
            
        except Exception as e:
            logger.error(f"获取资金失败: {e}")
            return {}
    
    def get_pending_orders(self) -> List[Order]:
        """获取挂单"""
        if not self.is_connected():
            return []
            
        try:
            # easytrader 获取当日委托
            entrusts = self._client.entrust
            
            orders = []
            for e in entrusts:
                order = Order(
                    order_id=str(e.get('委托编号', '')),
                    symbol=e.get('证券代码', ''),
                    side=OrderSide.BUY if '买' in e.get('委托操作', '') else OrderSide.SELL,
                    price=float(e.get('委托价格', 0)),
                    quantity=int(e.get('委托数量', 0)),
                    filled_quantity=int(e.get('成交数量', 0)),
                    filled_price=float(e.get('成交价格', 0)),
                )
                
                # 映射状态
                status_str = e.get('委托状态', '')
                if '已成' in status_str:
                    order.status = OrderStatus.FILLED
                elif '部成' in status_str:
                    order.status = OrderStatus.PARTIAL
                elif '已撤' in status_str:
                    order.status = OrderStatus.CANCELLED
                elif '废单' in status_str:
                    order.status = OrderStatus.REJECTED
                else:
                    order.status = OrderStatus.SUBMITTED
                    
                orders.append(order)
                
            return orders
            
        except Exception as e:
            logger.error(f"获取挂单失败: {e}")
            return []
    
    def refresh(self):
        """刷新客户端状态"""
        if self.is_connected():
            try:
                self._client.refresh()
            except:
                pass
