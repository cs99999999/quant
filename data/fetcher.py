"""
数据拉取器 - 基于 AkShare
=========================
支持日线和分钟级数据
"""
from __future__ import annotations
import time
from datetime import datetime, timedelta
from typing import Optional, List, Dict
import akshare as ak
import pandas as pd
from loguru import logger


class DataFetcher:
    """
    数据拉取器
    ----------
    封装 AkShare 接口，统一数据格式
    """
    
    # 数据列统一命名
    COLUMN_MAP = {
        '日期': 'date',
        '时间': 'time',
        '开盘': 'open',
        '收盘': 'close',
        '最高': 'high',
        '最低': 'low',
        '成交量': 'volume',
        '成交额': 'amount',
        '振幅': 'amplitude',
        '涨跌幅': 'pct_change',
        '涨跌额': 'change',
        '换手率': 'turnover',
    }
    
    def __init__(self, cache_dir: str = "./data/cache"):
        self.cache_dir = cache_dir
        self._request_interval = 1.0  # 请求间隔（秒），避免被封
        self._max_retries = 3  # 最大重试次数
        
    def _normalize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """统一列名"""
        df = df.rename(columns=self.COLUMN_MAP)
        # 确保关键列存在
        for col in ['open', 'high', 'low', 'close', 'volume']:
            if col not in df.columns:
                logger.warning(f"缺少列: {col}")
        return df
    
    def _throttle(self):
        """请求限流"""
        time.sleep(self._request_interval)
    
    # ==================== 日线数据 ====================
    
    def get_daily(
        self, 
        symbol: str, 
        start_date: str = "20240101",
        end_date: str = "",
        adjust: str = "qfq"  # qfq前复权 | hfq后复权 | 空字符串不复权
    ) -> pd.DataFrame:
        """
        获取日线数据
        
        Args:
            symbol: 股票代码（6位数字，如 000001）
            start_date: 开始日期 YYYYMMDD
            end_date: 结束日期 YYYYMMDD
            adjust: 复权方式
            
        Returns:
            DataFrame: OHLCV 数据
        """
        if not end_date:
            end_date = datetime.now().strftime("%Y%m%d")
            
        logger.info(f"拉取日线: {symbol} ({start_date} ~ {end_date})")
        
        for attempt in range(self._max_retries):
            try:
                self._throttle()
                df = ak.stock_zh_a_hist(
                    symbol=symbol,
                    period="daily",
                    start_date=start_date,
                    end_date=end_date,
                    adjust=adjust
                )
                
                if df is None or df.empty:
                    logger.warning(f"无数据: {symbol}")
                    return pd.DataFrame()
                    
                df = self._normalize_columns(df)
                df['symbol'] = symbol
                df['freq'] = 'daily'
                df['date'] = pd.to_datetime(df['date'])
                df = df.set_index('date').sort_index()
                
                logger.info(f"日线数据: {symbol} 共 {len(df)} 条")
                return df
                
            except Exception as e:
                if attempt < self._max_retries - 1:
                    wait = (attempt + 1) * 2
                    logger.warning(f"拉取日线重试 ({attempt+1}/{self._max_retries}): {symbol} - {e}")
                    import time
                    time.sleep(wait)
                else:
                    logger.error(f"拉取日线失败 [{symbol}]: {e}")
                    return pd.DataFrame()
    
    # ==================== 分钟线数据 ====================
    
    def get_minute(
        self,
        symbol: str,
        period: int = 5,  # 1/5/15/30/60 分钟
        start_date: str = "",
        end_date: str = "",
        adjust: str = "qfq"
    ) -> pd.DataFrame:
        """
        获取分钟线数据
        
        Args:
            symbol: 股票代码
            period: 分钟级别（1/5/15/30/60）
            start_date: 开始日期 YYYYMMDD（为空则取最近5天）
            end_date: 结束日期 YYYYMMDD
            
        Returns:
            DataFrame: 分钟级 OHLCV 数据
        """
        period_map = {1: "1", 5: "5", 15: "15", 30: "30", 60: "60"}
        if period not in period_map:
            raise ValueError(f"不支持的分钟级别: {period}，支持: {list(period_map.keys())}")
            
        if not start_date:
            # 分钟数据默认取最近5天
            start_date = (datetime.now() - timedelta(days=5)).strftime("%Y%m%d")
        if not end_date:
            end_date = datetime.now().strftime("%Y%m%d")
            
        logger.info(f"拉取分钟线: {symbol} {period}分钟 ({start_date} ~ {end_date})")
        
        try:
            df = ak.stock_zh_a_hist_min_em(
                symbol=symbol,
                period=period_map[period],
                start_date=f"{start_date} 09:30:00",
                end_date=f"{end_date} 15:00:00",
                adjust=adjust
            )
            
            if df is None or df.empty:
                logger.warning(f"无分钟数据: {symbol}")
                return pd.DataFrame()
                
            df = self._normalize_columns(df)
            df['symbol'] = symbol
            df['freq'] = f'{period}min'
            
            # 处理时间列
            if 'time' in df.columns:
                df['datetime'] = pd.to_datetime(df['time'])
                df = df.set_index('datetime').sort_index()
            elif 'date' in df.columns:
                df['datetime'] = pd.to_datetime(df['date'])
                df = df.set_index('datetime').sort_index()
                
            logger.info(f"分钟数据: {symbol} {period}分钟 共 {len(df)} 条")
            return df
            
        except Exception as e:
            logger.error(f"拉取分钟线失败 [{symbol} {period}分钟]: {e}")
            return pd.DataFrame()
    
    # ==================== ETF 数据 ====================
    
    def get_etf_daily(
        self,
        symbol: str,
        start_date: str = "20240101",
        end_date: str = ""
    ) -> pd.DataFrame:
        """获取 ETF 日线数据"""
        if not end_date:
            end_date = datetime.now().strftime("%Y%m%d")
            
        logger.info(f"拉取ETF日线: {symbol} ({start_date} ~ {end_date})")
        
        try:
            df = ak.fund_etf_hist_em(
                symbol=symbol,
                period="daily",
                start_date=start_date,
                end_date=end_date,
                adjust="qfq"
            )
            
            if df is None or df.empty:
                return pd.DataFrame()
                
            df = self._normalize_columns(df)
            df['symbol'] = symbol
            df['freq'] = 'daily'
            df['date'] = pd.to_datetime(df['date'])
            df = df.set_index('date').sort_index()
            
            logger.info(f"ETF日线: {symbol} 共 {len(df)} 条")
            return df
            
        except Exception as e:
            logger.error(f"拉取ETF日线失败 [{symbol}]: {e}")
            return pd.DataFrame()
    
    def get_etf_minute(
        self,
        symbol: str,
        period: int = 5,
        start_date: str = "",
        end_date: str = ""
    ) -> pd.DataFrame:
        """获取 ETF 分钟线数据"""
        period_map = {1: "1", 5: "5", 15: "15", 30: "30", 60: "60"}
        
        if not start_date:
            start_date = (datetime.now() - timedelta(days=5)).strftime("%Y%m%d")
        if not end_date:
            end_date = datetime.now().strftime("%Y%m%d")
            
        logger.info(f"拉取ETF分钟线: {symbol} {period}分钟")
        
        try:
            df = ak.fund_etf_hist_min_em(
                symbol=symbol,
                period=period_map[period],
                start_date=f"{start_date} 09:30:00",
                end_date=f"{end_date} 15:00:00",
                adjust="qfq"
            )
            
            if df is None or df.empty:
                return pd.DataFrame()
                
            df = self._normalize_columns(df)
            df['symbol'] = symbol
            df['freq'] = f'{period}min'
            
            if 'time' in df.columns:
                df['datetime'] = pd.to_datetime(df['time'])
                df = df.set_index('datetime').sort_index()
            elif 'date' in df.columns:
                df['datetime'] = pd.to_datetime(df['date'])
                df = df.set_index('datetime').sort_index()
                
            logger.info(f"ETF分钟线: {symbol} {period}分钟 共 {len(df)} 条")
            return df
            
        except Exception as e:
            logger.error(f"拉取ETF分钟线失败 [{symbol}]: {e}")
            return pd.DataFrame()
    
    # ==================== 实时行情 ====================
    
    def get_realtime(self, symbols: List[str] = None) -> pd.DataFrame:
        """
        获取实时行情
        
        Args:
            symbols: 股票代码列表，None则获取全市场
            
        Returns:
            DataFrame: 实时行情数据
        """
        logger.info("拉取实时行情...")
        
        try:
            df = ak.stock_zh_a_spot_em()
            
            if df is None or df.empty:
                return pd.DataFrame()
                
            df = self._normalize_columns(df)
            
            # 重命名代码列
            if '代码' in df.columns:
                df['symbol'] = df['代码']
            elif 'code' in df.columns:
                df['symbol'] = df['code']
                
            if symbols:
                df = df[df['symbol'].isin(symbols)]
                
            return df
            
        except Exception as e:
            logger.error(f"拉取实时行情失败: {e}")
            return pd.DataFrame()
    
    # ==================== 基本面数据 ====================
    
    def get_stock_info(self, symbol: str) -> Dict:
        """获取股票基本信息"""
        try:
            df = ak.stock_individual_info_em(symbol=symbol)
            if df is not None and not df.empty:
                return dict(zip(df.iloc[:, 0], df.iloc[:, 1]))
        except Exception as e:
            logger.error(f"获取股票信息失败 [{symbol}]: {e}")
        return {}
    
    def get_financial(self, symbol: str) -> pd.DataFrame:
        """获取财务数据（PE/PB/ROE）"""
        try:
            df = ak.stock_a_indicator_lg(symbol=symbol)
            if df is not None and not df.empty:
                return df.tail(20)  # 最近20期
        except Exception as e:
            logger.error(f"获取财务数据失败 [{symbol}]: {e}")
        return pd.DataFrame()
    
    # ==================== 指数数据 ====================
    
    def get_index_daily(
        self,
        symbol: str = "000300",  # 默认沪深300
        start_date: str = "20240101",
        end_date: str = ""
    ) -> pd.DataFrame:
        """获取指数日线"""
        if not end_date:
            end_date = datetime.now().strftime("%Y%m%d")
            
        try:
            df = ak.stock_zh_index_daily_em(
                symbol=f"sh{symbol}" if symbol.startswith("0") else f"sz{symbol}",
                start_date=start_date,
                end_date=end_date
            )
            
            if df is not None and not df.empty:
                df = self._normalize_columns(df)
                df['date'] = pd.to_datetime(df['date'])
                df = df.set_index('date').sort_index()
                return df
                
        except Exception as e:
            logger.error(f"拉取指数数据失败 [{symbol}]: {e}")
            
        return pd.DataFrame()
