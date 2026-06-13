"""
事件总线 - 量化框架的核心通信机制
=================================
所有模块通过事件总线通信，实现松耦合
"""
from __future__ import annotations
import time
from enum import Enum, auto
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional
from collections import defaultdict
from loguru import logger


class EventType(Enum):
    """事件类型"""
    # 数据事件
    TICK = auto()           # Tick数据
    BAR = auto()            # K线数据
    ORDERBOOK = auto()      # 盘口数据
    
    # 策略事件
    SIGNAL = auto()         # 交易信号
    INDICATOR = auto()      # 指标更新
    
    # 交易事件
    ORDER = auto()          # 下单
    ORDER_REJECT = auto()   # �单
    ORDER_FILL = auto()     # 成交
    ORDER_CANCEL = auto()   # 撤单
    
    # 风控事件
    RISK_ALERT = auto()     # 风控告警
    POSITION_UPDATE = auto() # 仓位变动
    
    # 系统事件
    START = auto()          # 系统启动
    STOP = auto()           # 系统停止
    HEARTBEAT = auto()      # 心跳
    ERROR = auto()          # 错误


@dataclass
class Event:
    """事件对象"""
    event_type: EventType
    data: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    source: str = ""
    
    def __post_init__(self):
        if 'timestamp' not in self.data:
            self.data['timestamp'] = self.timestamp


class EventBus:
    """
    事件总线
    --------
    支持同步/异步事件处理
    支持事件优先级
    支持事件过滤
    """
    
    def __init__(self):
        # 事件处理器注册表: {EventType: [(callback, priority, filter_fn)]}
        self._handlers: Dict[EventType, List[tuple]] = defaultdict(list)
        # 通配符处理器（接收所有事件）
        self._wildcard_handlers: List[tuple] = []
        # 事件历史（用于调试）
        self._history: List[Event] = []
        self._max_history = 1000
        # 统计
        self._stats: Dict[str, int] = defaultdict(int)
        
    def subscribe(
        self, 
        event_type: EventType, 
        handler: Callable[[Event], None],
        priority: int = 0,
        filter_fn: Optional[Callable[[Event], bool]] = None
    ):
        """
        订阅事件
        
        Args:
            event_type: 事件类型
            handler: 处理函数
            priority: 优先级（越小越优先）
            filter_fn: 过滤函数，返回True才触发
        """
        self._handlers[event_type].append((handler, priority, filter_fn))
        self._handlers[event_type].sort(key=lambda x: x[1])
        logger.debug(f"订阅事件: {event_type.name} -> {handler.__qualname__}")
        
    def subscribe_all(
        self, 
        handler: Callable[[Event], None],
        priority: int = 0
    ):
        """订阅所有事件"""
        self._wildcard_handlers.append((handler, priority, None))
        self._wildcard_handlers.sort(key=lambda x: x[1])
        
    def unsubscribe(self, event_type: EventType, handler: Callable):
        """取消订阅"""
        self._handlers[event_type] = [
            (h, p, f) for h, p, f in self._handlers[event_type] 
            if h != handler
        ]
        
    def publish(self, event: Event):
        """
        发布事件（同步）
        
        Args:
            event: 事件对象
        """
        self._stats[event.event_type.name] += 1
        
        # 记录历史
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]
        
        # 处理特定类型的处理器
        for handler, priority, filter_fn in self._handlers.get(event.event_type, []):
            try:
                if filter_fn and not filter_fn(event):
                    continue
                handler(event)
            except Exception as e:
                logger.error(f"事件处理错误 [{event.event_type.name}]: {e}")
                # 发布错误事件
                self._publish_error(event, e)
                
        # 处理通配符处理器
        for handler, priority, filter_fn in self._wildcard_handlers:
            try:
                if filter_fn and not filter_fn(event):
                    continue
                handler(event)
            except Exception as e:
                logger.error(f"通配符处理错误: {e}")
                
    def _publish_error(self, original_event: Event, error: Exception):
        """发布错误事件（避免递归）"""
        error_event = Event(
            event_type=EventType.ERROR,
            data={
                'original_event': original_event,
                'error': str(error),
                'traceback': error.__traceback__
            },
            source='EventBus'
        )
        # 直接调用通配符处理器，不再publish
        for handler, _, _ in self._wildcard_handlers:
            try:
                handler(error_event)
            except:
                pass
                
    def get_stats(self) -> Dict[str, int]:
        """获取事件统计"""
        return dict(self._stats)
        
    def get_history(self, limit: int = 100) -> List[Event]:
        """获取事件历史"""
        return self._history[-limit:]
        
    def clear_history(self):
        """清空事件历史"""
        self._history.clear()
        
    def handler_count(self, event_type: EventType) -> int:
        """获取某事件的处理器数量"""
        return len(self._handlers.get(event_type, []))
