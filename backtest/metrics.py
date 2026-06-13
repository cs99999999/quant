"""
绩效指标计算
============
"""
import numpy as np
import pandas as pd
from typing import List, Dict, Optional
from loguru import logger


def calculate_metrics(
    portfolio_history: List[dict],
    initial_capital: float,
    trades: List[dict],
    benchmark_data: Optional[pd.DataFrame] = None,
    risk_free_rate: float = 0.03
) -> Dict[str, float]:
    """
    计算回测绩效指标
    
    Args:
        portfolio_history: 组合历史记录
        initial_capital: 初始资金
        trades: 交易记录
        benchmark_data: 基准数据
        risk_free_rate: 无风险利率（默认3%）
        
    Returns:
        绩效指标字典
    """
    if not portfolio_history:
        return {}
    
    # 提取总权益曲线
    total_values = [h['total_value'] for h in portfolio_history]
    times = [h['time'] for h in portfolio_history]
    
    total_values = np.array(total_values)
    returns = np.diff(total_values) / total_values[:-1]
    
    metrics = {}
    
    # ==================== 收益指标 ====================
    
    # 总收益
    final_value = total_values[-1]
    total_return = (final_value - initial_capital) / initial_capital
    metrics['total_return'] = total_return * 100
    
    # 年化收益
    if len(times) > 1:
        days = (times[-1] - times[0]).days if hasattr(times[0], 'days') else len(times) / 252
        if days > 0:
            annual_return = ((final_value / initial_capital) ** (252 / max(days, 1))) - 1
            metrics['annual_return'] = annual_return * 100
        else:
            metrics['annual_return'] = 0
    else:
        metrics['annual_return'] = 0
    
    # ==================== 风险指标 ====================
    
    # 波动率（年化）
    if len(returns) > 1:
        volatility = np.std(returns) * np.sqrt(252)
        metrics['volatility'] = volatility * 100
    else:
        metrics['volatility'] = 0
    
    # 夏普比率
    if len(returns) > 1 and metrics['volatility'] > 0:
        excess_returns = returns - risk_free_rate / 252
        sharpe = np.mean(excess_returns) / np.std(returns) * np.sqrt(252)
        metrics['sharpe_ratio'] = sharpe
    else:
        metrics['sharpe_ratio'] = 0
    
    # 最大回撤
    peak = total_values[0]
    max_drawdown = 0
    max_drawdown_start = 0
    max_drawdown_end = 0
    current_start = 0
    
    for i in range(1, len(total_values)):
        if total_values[i] > peak:
            peak = total_values[i]
            current_start = i
            
        drawdown = (peak - total_values[i]) / peak
        if drawdown > max_drawdown:
            max_drawdown = drawdown
            max_drawdown_start = current_start
            max_drawdown_end = i
    
    metrics['max_drawdown'] = max_drawdown * 100
    
    # Calmar比率
    if metrics['max_drawdown'] > 0:
        metrics['calmar_ratio'] = metrics['annual_return'] / metrics['max_drawdown']
    else:
        metrics['calmar_ratio'] = 0
    
    # Sortino比率
    if len(returns) > 1:
        downside_returns = returns[returns < 0]
        if len(downside_returns) > 0:
            downside_vol = np.std(downside_returns) * np.sqrt(252)
            if downside_vol > 0:
                metrics['sortino_ratio'] = (metrics['annual_return'] / 100 - risk_free_rate) / downside_vol
            else:
                metrics['sortino_ratio'] = 0
        else:
            metrics['sortino_ratio'] = 0
    else:
        metrics['sortino_ratio'] = 0
    
    # ==================== 交易指标 ====================
    
    if trades:
        # 胜率
        sell_trades = [t for t in trades if t['action'] == 'SELL']
        winning_trades = [t for t in sell_trades if t.get('pnl', 0) > 0]
        
        metrics['total_trades'] = len(trades)
        metrics['sell_trades'] = len(sell_trades)
        metrics['winning_trades'] = len(winning_trades)
        metrics['win_rate'] = len(winning_trades) / len(sell_trades) * 100 if sell_trades else 0
        
        # 盈亏比
        wins = [t.get('pnl', 0) for t in sell_trades if t.get('pnl', 0) > 0]
        losses = [abs(t.get('pnl', 0)) for t in sell_trades if t.get('pnl', 0) < 0]
        
        if wins and losses:
            metrics['profit_factor'] = np.mean(wins) / np.mean(losses)
        else:
            metrics['profit_factor'] = 0
        
        # 平均盈亏
        if sell_trades:
            metrics['avg_pnl'] = np.mean([t.get('pnl', 0) for t in sell_trades])
            metrics['avg_win'] = np.mean(wins) if wins else 0
            metrics['avg_loss'] = np.mean(losses) if losses else 0
    else:
        metrics['total_trades'] = 0
        metrics['win_rate'] = 0
        metrics['profit_factor'] = 0
    
    # ==================== 基准对比 ====================
    
    if benchmark_data is not None and not benchmark_data.empty:
        bench_returns = benchmark_data['close'].pct_change().dropna().values
        if len(bench_returns) > 0 and len(returns) > 0:
            # 截断到相同长度
            min_len = min(len(returns), len(bench_returns))
            returns_trimmed = returns[:min_len]
            bench_trimmed = bench_returns[:min_len]
            
            # 超额收益
            excess = returns_trimmed - bench_trimmed
            metrics['excess_return'] = np.sum(excess) * 100
            
            # 信息比率
            tracking_error = np.std(excess) * np.sqrt(252)
            if tracking_error > 0:
                metrics['information_ratio'] = np.mean(excess) * 252 / tracking_error
            
            # Beta
            if np.std(bench_trimmed) > 0:
                metrics['beta'] = np.cov(returns_trimmed, bench_trimmed)[0][1] / np.var(bench_trimmed)
    
    # ==================== 其他指标 ====================
    
    # 平均持仓天数
    if trades:
        buy_dates = [t['time'] for t in trades if t['action'] == 'BUY']
        sell_dates = [t['time'] for t in trades if t['action'] == 'SELL']
        if buy_dates and sell_dates:
            # 简化计算
            metrics['avg_holding_days'] = len(portfolio_history) / max(len(sell_trades), 1)
    
    return metrics


def print_metrics(metrics: dict):
    """格式化输出绩效指标"""
    from rich.console import Console
    from rich.table import Table
    
    console = Console()
    table = Table(title="📊 回测绩效报告")
    
    table.add_column("指标", style="cyan")
    table.add_column("数值", style="green")
    
    # 收益
    table.add_row("📈 总收益", f"{metrics.get('total_return', 0):+.2f}%")
    table.add_row("📈 年化收益", f"{metrics.get('annual_return', 0):+.2f}%")
    
    # 风险
    table.add_row("📉 最大回撤", f"{metrics.get('max_drawdown', 0):.2f}%")
    table.add_row("📊 波动率", f"{metrics.get('volatility', 0):.2f}%")
    
    # 风险调整收益
    table.add_row("⚡ 夏普比率", f"{metrics.get('sharpe_ratio', 0):.2f}")
    table.add_row("⚡ Sortino", f"{metrics.get('sortino_ratio', 0):.2f}")
    table.add_row("⚡ Calmar", f"{metrics.get('calmar_ratio', 0):.2f}")
    
    # 交易
    table.add_row("🔢 总交易次数", str(metrics.get('total_trades', 0)))
    table.add_row("🎯 胜率", f"{metrics.get('win_rate', 0):.1f}%")
    table.add_row("💰 盈亏比", f"{metrics.get('profit_factor', 0):.2f}")
    
    # 基准
    if 'excess_return' in metrics:
        table.add_row("📈 超额收益", f"{metrics['excess_return']:+.2f}%")
        table.add_row("📊 信息比率", f"{metrics.get('information_ratio', 0):.2f}")
    
    console.print(table)
