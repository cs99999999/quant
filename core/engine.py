"""
主引擎 - 整合所有模块
=====================
"""
from __future__ import annotations
import time
import yaml
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime
from loguru import logger

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.event_bus import EventBus, Event, EventType
from core.logger import setup_logger
from data.fetcher import DataFetcher
from data.storage import DataStorage
from strategy.base import Strategy
from backtest.engine import BacktestEngine
from execution.huatai import HuataiExecution
from risk.manager import RiskManager


class TradingEngine:
    """
    量化交易主引擎
    
    整合：数据 → 策略 → 回测/实盘 → 风控 → 监控
    """
    
    def __init__(self, config_path: str = "config/settings.yaml"):
        """
        初始化引擎
        
        Args:
            config_path: 配置文件路径
        """
        # 加载配置
        self.config = self._load_config(config_path)
        
        # 初始化日志
        log_config = self.config.get('logging', {})
        setup_logger(
            log_dir=log_config.get('dir', './logs'),
            level=log_config.get('level', 'INFO')
        )
        
        logger.info("=" * 50)
        logger.info("🚀 量化交易引擎启动")
        logger.info("=" * 50)
        
        # 核心组件
        self.event_bus = EventBus()
        self.data_fetcher = DataFetcher(
            cache_dir=self.config.get('data', {}).get('cache_dir', './data/cache')
        )
        self.data_storage = DataStorage(
            data_dir=self.config.get('data', {}).get('data_dir', './data/hist')
        )
        self.risk_manager = RiskManager(self.config.get('risk', {}))
        
        # 引擎模式
        self.mode = self.config.get('mode', 'backtest')
        
        # 回测引擎
        self.backtest_engine = None
        
        # 实盘执行
        self.execution = None
        if self.mode == 'live':
            self.execution = HuataiExecution(
                self.config.get('execution', {}).get('easytrader', {})
            )
        
        # 状态
        self._running = False
        self._strategy: Optional[Strategy] = None
        
    def _load_config(self, config_path: str) -> dict:
        """加载配置"""
        path = Path(config_path)
        if path.exists():
            with open(path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
                logger.info(f"配置加载: {config_path}")
                return config
        else:
            logger.warning(f"配置文件不存在: {config_path}，使用默认配置")
            return {}
    
    # ==================== 数据管理 ====================
    
    def fetch_data(
        self, 
        symbols: list, 
        freq: str = "daily",
        start_date: str = "20240101",
        end_date: str = "",
        use_cache: bool = True
    ) -> Dict[str, Any]:
        """
        拉取数据
        
        Args:
            symbols: 股票代码列表
            freq: 频率 (daily/5min/15min/30min/60min)
            start_date: 开始日期
            end_date: 结束日期
            use_cache: 是否使用缓存
            
        Returns:
            {symbol: DataFrame}
        """
        data = {}
        
        for symbol in symbols:
            # 尝试从缓存加载
            if use_cache:
                if freq == "daily":
                    cached = self.data_storage.load_daily(symbol)
                else:
                    period = int(freq.replace("min", ""))
                    cached = self.data_storage.load_minute(symbol, period)
                    
                if cached is not None and not cached.empty:
                    logger.info(f"从缓存加载: {symbol} ({len(cached)} 条)")
                    data[symbol] = cached
                    continue
            
            # 从网络拉取
            if freq == "daily":
                df = self.data_fetcher.get_daily(symbol, start_date, end_date)
                if not df.empty:
                    self.data_storage.save_daily(symbol, df)
            else:
                period = int(freq.replace("min", ""))
                df = self.data_fetcher.get_minute(symbol, period, start_date, end_date)
                if not df.empty:
                    self.data_storage.save_minute(symbol, period, df)
                    
            if df is not None and not df.empty:
                data[symbol] = df
                
            time.sleep(0.3)  # 限速
        
        logger.info(f"数据加载完成: {len(data)}/{len(symbols)} 只")
        return data
    
    # ==================== 策略管理 ====================
    
    def set_strategy(self, strategy: Strategy):
        """设置策略"""
        self._strategy = strategy
        logger.info(f"策略设置: {strategy.name}")
    
    # ==================== 回测 ====================
    
    def run_backtest(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        运行回测
        
        Args:
            data: {symbol: DataFrame}
            
        Returns:
            回测结果
        """
        if not self._strategy:
            raise ValueError("请先设置策略")
            
        bt_config = self.config.get('backtest', {})
        
        self.backtest_engine = BacktestEngine(bt_config)
        self.backtest_engine.set_strategy(self._strategy)
        self.backtest_engine.set_data(data)
        
        # 运行
        results = self.backtest_engine.run()
        
        return results
    
    # ==================== 实盘 ====================
    
    def start_live(self):
        """启动实盘模式"""
        if self.mode != 'live':
            logger.error("当前非实盘模式")
            return
            
        logger.info("启动实盘交易...")
        
        # 连接券商
        if self.execution:
            success = self.execution.connect()
            if not success:
                logger.error("券商连接失败")
                return
        
        self._running = True
        logger.info("✅ 实盘交易已启动")
    
    def stop_live(self):
        """停止实盘"""
        self._running = False
        if self.execution:
            self.execution.disconnect()
        logger.info("实盘交易已停止")
    
    def execute_signal(self, signal) -> bool:
        """
        执行交易信号（实盘模式）
        """
        if self.mode != 'live' or not self.execution:
            return False
            
        # 风控检查
        balance = self.execution.get_balance()
        positions = {p['symbol']: p for p in self.execution.get_positions()}
        
        approved, reason = self.risk_manager.check_signal(
            signal=signal,
            portfolio_value=balance.get('total', 0),
            cash=balance.get('available', 0),
            current_positions=positions
        )
        
        if not approved:
            logger.warning(f"风控拒绝: {reason}")
            return False
        
        # 执行交易
        from ..strategy.base import SignalType
        if signal.signal_type == SignalType.BUY:
            order = self.execution.buy(signal.symbol, signal.price, signal.quantity)
        elif signal.signal_type == SignalType.SELL:
            order = self.execution.sell(signal.symbol, signal.price, signal.quantity)
        else:
            return False
            
        return order is not None and order.is_active
    
    # ==================== 状态查询 ====================
    
    def get_status(self) -> dict:
        """获取引擎状态"""
        return {
            'mode': self.mode,
            'running': self._running,
            'strategy': self._strategy.name if self._strategy else None,
            'connected': self.execution.is_connected() if self.execution else False,
            'risk_status': self.risk_manager.get_risk_status(),
        }
