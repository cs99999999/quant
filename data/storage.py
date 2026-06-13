"""
数据存储 - Parquet + SQLite 混合存储
====================================
"""
from __future__ import annotations
from pathlib import Path
from typing import Optional
import pandas as pd
from loguru import logger


class DataStorage:
    """
    数据存储管理
    -----------
    - 历史数据: Parquet（高效压缩 + 快速读取）
    - 交易记录: SQLite（事务安全 + 关系查询）
    """
    
    def __init__(self, data_dir: str = "./data/hist"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
    # ==================== Parquet 存储 ====================
    
    def save_parquet(self, df: pd.DataFrame, key: str):
        """
        保存 DataFrame 到 CSV（兼容 Parquet 接口）
        
        Args:
            df: 数据
            key: 文件名（不含扩展名）
        """
        path = self.data_dir / f"{key}.csv"
        df.to_csv(path, encoding='utf-8')
        logger.debug(f"保存 CSV: {path}")
        
    def load_parquet(self, key: str) -> Optional[pd.DataFrame]:
        """
        从 CSV 加载数据
        
        Args:
            key: 文件名（不含扩展名）
        """
        path = self.data_dir / f"{key}.csv"
        if not path.exists():
            return None
            
        try:
            df = pd.read_csv(path, index_col=0, encoding='utf-8')
            logger.debug(f"加载 CSV: {path} ({len(df)} 行)")
            return df
        except Exception as e:
            logger.error(f"加载 CSV 失败 [{path}]: {e}")
            return None
    
    def save_daily(self, symbol: str, df: pd.DataFrame):
        """保存日线数据"""
        self.save_parquet(df, f"daily_{symbol}")
        
    def load_daily(self, symbol: str) -> Optional[pd.DataFrame]:
        """加载日线数据"""
        return self.load_parquet(f"daily_{symbol}")
    
    def save_minute(self, symbol: str, period: int, df: pd.DataFrame):
        """保存分钟线数据"""
        self.save_parquet(df, f"minute_{symbol}_{period}m")
        
    def load_minute(self, symbol: str, period: int = 5) -> Optional[pd.DataFrame]:
        """加载分钟线数据"""
        return self.load_parquet(f"minute_{symbol}_{period}m")
    
    def save_etf(self, symbol: str, df: pd.DataFrame, freq: str = "daily"):
        """保存 ETF 数据"""
        self.save_parquet(df, f"etf_{freq}_{symbol}")
        
    def load_etf(self, symbol: str, freq: str = "daily") -> Optional[pd.DataFrame]:
        """加载 ETF 数据"""
        return self.load_parquet(f"etf_{freq}_{symbol}")
    
    # ==================== SQLite 存储 ====================
    
    def get_sqlite_engine(self):
        """获取 SQLite 引擎"""
        from sqlalchemy import create_engine
        db_path = self.data_dir / "trading.db"
        return create_engine(f"sqlite:///{db_path}")
    
    def save_trade(self, trade_record: dict):
        """
        保存交易记录
        
        Args:
            trade_record: {
                'timestamp': datetime,
                'symbol': str,
                'action': str,  # BUY/SELL
                'price': float,
                'quantity': int,
                'commission': float,
                'strategy': str,
                'signal': str,
            }
        """
        from sqlalchemy import text
        engine = self.get_sqlite_engine()
        
        with engine.connect() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    symbol TEXT,
                    action TEXT,
                    price REAL,
                    quantity INTEGER,
                    amount REAL,
                    commission REAL,
                    strategy TEXT,
                    signal TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """))
            
            conn.execute(text("""
                INSERT INTO trades (timestamp, symbol, action, price, quantity, amount, commission, strategy, signal)
                VALUES (:timestamp, :symbol, :action, :price, :quantity, :amount, :commission, :strategy, :signal)
            """), {
                'timestamp': str(trade_record.get('timestamp', '')),
                'symbol': trade_record['symbol'],
                'action': trade_record['action'],
                'price': trade_record['price'],
                'quantity': trade_record['quantity'],
                'amount': trade_record['price'] * trade_record['quantity'],
                'commission': trade_record.get('commission', 0),
                'strategy': trade_record.get('strategy', ''),
                'signal': trade_record.get('signal', ''),
            })
            conn.commit()
            
    def load_trades(self, start_date: str = "", end_date: str = "") -> pd.DataFrame:
        """加载交易记录"""
        engine = self.get_sqlite_engine()
        query = "SELECT * FROM trades"
        conditions = []
        
        if start_date:
            conditions.append(f"timestamp >= '{start_date}'")
        if end_date:
            conditions.append(f"timestamp <= '{end_date}'")
            
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
            
        query += " ORDER BY timestamp DESC"
        
        try:
            return pd.read_sql(query, engine)
        except:
            return pd.DataFrame()
    
    def save_position(self, position: dict):
        """保存持仓快照"""
        from sqlalchemy import text
        engine = self.get_sqlite_engine()
        
        with engine.connect() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    symbol TEXT,
                    quantity INTEGER,
                    avg_cost REAL,
                    market_value REAL,
                    unrealized_pnl REAL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """))
            
            conn.execute(text("""
                INSERT INTO positions (timestamp, symbol, quantity, avg_cost, market_value, unrealized_pnl)
                VALUES (:timestamp, :symbol, :quantity, :avg_cost, :market_value, :unrealized_pnl)
            """), position)
            conn.commit()
            
    # ==================== 数据管理 ====================
    
    def list_files(self, pattern: str = "*.csv") -> list:
        """列出数据文件"""
        return [f.stem for f in self.data_dir.glob(pattern)]
    
    def get_data_info(self) -> dict:
        """获取存储信息"""
        files = list(self.data_dir.glob("*.parquet"))
        total_size = sum(f.stat().st_size for f in files)
        
        return {
            'file_count': len(files),
            'total_size_mb': round(total_size / 1024 / 1024, 2),
            'files': [f.stem for f in files]
        }
