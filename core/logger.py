"""
日志系统 - 基于 loguru 的统一日志
=================================
"""
import sys
from pathlib import Path
from loguru import logger


def setup_logger(
    log_dir: str = "./logs",
    level: str = "INFO",
    rotation: str = "100 MB",
    retention: str = "30 days"
):
    """
    配置日志系统
    
    Args:
        log_dir: 日志目录
        level: 日志级别
        rotation: 日志轮转大小
        retention: 日志保留时间
    """
    # 创建日志目录
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    
    # 移除默认处理器
    logger.remove()
    
    # 控制台输出（带颜色）
    logger.add(
        sys.stdout,
        level=level,
        format="<green>{time:HH:mm:ss}</green> | "
               "<level>{level: <8}</level> | "
               "<cyan>{name}</cyan>:<cyan>{function}</cyan> | "
               "<level>{message}</level>",
        colorize=True
    )
    
    # 全量日志文件
    logger.add(
        f"{log_dir}/quant_{{time:YYYY-MM-DD}}.log",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} | {message}",
        rotation=rotation,
        retention=retention,
        encoding="utf-8"
    )
    
    # 交易日志（单独记录下单/成交）
    logger.add(
        f"{log_dir}/trade_{{time:YYYY-MM-DD}}.log",
        level="INFO",
        format="{time:YYYY-MM-DD HH:mm:ss} | {message}",
        rotation=rotation,
        retention=retention,
        filter=lambda record: "trade" in record["extra"],
        encoding="utf-8"
    )
    
    # 错误日志
    logger.add(
        f"{log_dir}/error_{{time:YYYY-MM-DD}}.log",
        level="ERROR",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{function}:{line} | {message}\n{exception}",
        rotation=rotation,
        retention=retention,
        encoding="utf-8"
    )
    
    # 创建交易日志专用logger
    trade_logger = logger.bind(trade=True)
    
    logger.info("日志系统初始化完成")
    
    return trade_logger


# 交易日志快捷函数
def log_trade(action: str, symbol: str, price: float, quantity: int, **kwargs):
    """记录交易日志"""
    from loguru import logger as _logger
    trade_log = _logger.bind(trade=True)
    
    msg = f"[{action}] {symbol} | 价格: {price:.2f} | 数量: {quantity}"
    if kwargs:
        msg += " | " + " | ".join(f"{k}: {v}" for k, v in kwargs.items())
    
    trade_log.info(msg)
