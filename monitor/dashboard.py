"""
可视化仪表盘 - Matplotlib + HTML 报告
======================================
"""
from __future__ import annotations
import os
from pathlib import Path
from typing import Dict, List, Any
import pandas as pd
import numpy as np
from datetime import datetime
from loguru import logger

import matplotlib
matplotlib.use('Agg')  # 非交互模式
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.gridspec import GridSpec


class Dashboard:
    """
    可视化仪表盘
    -----------
    生成回测报告图表和 HTML 页面
    """
    
    def __init__(self, output_dir: str = "./output"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # 中文字体设置
        plt.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False
        plt.style.use('seaborn-v0_8-darkgrid')
        
    def generate_report(
        self, 
        results: Dict[str, Any],
        strategy_name: str = "Strategy",
        save_html: bool = True
    ) -> str:
        """
        生成完整回测报告
        
        Args:
            results: 回测结果（来自 BacktestEngine.run()）
            strategy_name: 策略名称
            save_html: 是否生成 HTML 报告
            
        Returns:
            报告输出目录路径
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_dir = self.output_dir / f"report_{strategy_name}_{timestamp}"
        report_dir.mkdir(parents=True, exist_ok=True)
        
        metrics = results.get('metrics', {})
        portfolio_history = results.get('portfolio_history', [])
        trades = results.get('trades', [])
        
        logger.info(f"生成报告: {report_dir}")
        
        # 1. 权益曲线图
        self._plot_equity_curve(portfolio_history, metrics, report_dir)
        
        # 2. 回撤图
        self._plot_drawdown(portfolio_history, report_dir)
        
        # 3. 月度收益热力图
        self._plot_monthly_returns(portfolio_history, report_dir)
        
        # 4. 交易分布图
        self._plot_trade_analysis(trades, report_dir)
        
        # 5. 持仓分布图
        self._plot_position_distribution(trades, report_dir)
        
        # 6. 生成 HTML 报告
        if save_html:
            self._generate_html_report(
                metrics=metrics,
                trades=trades,
                portfolio_history=portfolio_history,
                strategy_name=strategy_name,
                report_dir=report_dir,
                images=[
                    'equity_curve.png',
                    'drawdown.png',
                    'monthly_returns.png',
                    'trade_analysis.png',
                    'position_distribution.png'
                ]
            )
        
        logger.info(f"✅ 报告生成完成: {report_dir}")
        return str(report_dir)
    
    def _plot_equity_curve(self, portfolio_history: list, metrics: dict, report_dir: Path):
        """绘制权益曲线"""
        if not portfolio_history:
            return
            
        times = [h['time'] for h in portfolio_history]
        total_values = [h['total_value'] for h in portfolio_history]
        cash_values = [h['cash'] for h in portfolio_history]
        
        # 归一化
        initial = total_values[0] if total_values else 1
        normalized = [v / initial for v in total_values]
        
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 8), height_ratios=[3, 1])
        
        # 上图：权益曲线
        ax1.plot(times, normalized, color='#2196F3', linewidth=1.5, label='Portfolio')
        ax1.axhline(y=1, color='gray', linestyle='--', alpha=0.5, label='Initial')
        ax1.fill_between(times, 1, normalized, 
                         where=[n >= 1 for n in normalized], 
                         alpha=0.2, color='green', label='Profit')
        ax1.fill_between(times, 1, normalized, 
                         where=[n < 1 for n in normalized], 
                         alpha=0.2, color='red', label='Loss')
        
        ax1.set_title(f'Equity Curve | Return: {metrics.get("total_return", 0):+.2f}% | '
                      f'Sharpe: {metrics.get("sharpe_ratio", 0):.2f}', 
                      fontsize=14, fontweight='bold')
        ax1.set_ylabel('Normalized Value')
        ax1.legend(loc='upper left')
        ax1.grid(True, alpha=0.3)
        
        # 下图：现金占比
        cash_pct = [c / t * 100 if t > 0 else 100 for c, t in zip(cash_values, total_values)]
        ax2.fill_between(times, cash_pct, alpha=0.5, color='#FF9800')
        ax2.set_ylabel('Cash %')
        ax2.set_ylim(0, 100)
        ax2.grid(True, alpha=0.3)
        
        plt.tight_layout()
        fig.savefig(report_dir / 'equity_curve.png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        logger.debug("权益曲线图已生成")
    
    def _plot_drawdown(self, portfolio_history: list, report_dir: Path):
        """绘制回撤图"""
        if not portfolio_history:
            return
            
        times = [h['time'] for h in portfolio_history]
        total_values = np.array([h['total_value'] for h in portfolio_history])
        
        # 计算回撤
        peak = np.maximum.accumulate(total_values)
        drawdown = (peak - total_values) / peak * 100
        
        fig, ax = plt.subplots(figsize=(14, 4))
        
        ax.fill_between(times, drawdown, alpha=0.7, color='#F44336')
        ax.plot(times, drawdown, color='#D32F2F', linewidth=0.8)
        ax.set_title(f'Drawdown | Max: {np.max(drawdown):.2f}%', fontsize=12, fontweight='bold')
        ax.set_ylabel('Drawdown %')
        ax.invert_yaxis()
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        fig.savefig(report_dir / 'drawdown.png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        logger.debug("回撤图已生成")
    
    def _plot_monthly_returns(self, portfolio_history: list, report_dir: Path):
        """绘制月度收益热力图"""
        if not portfolio_history:
            return
            
        df = pd.DataFrame(portfolio_history)
        df['time'] = pd.to_datetime(df['time'])
        df = df.set_index('time')
        
        # 按月采样
        monthly = df['total_value'].resample('ME').last()
        monthly_returns = monthly.pct_change() * 100
        
        # 构建热力图数据
        years = monthly_returns.index.year.unique()
        months = range(1, 13)
        
        data = np.full((len(years), 12), np.nan)
        for i, year in enumerate(years):
            for j, month in enumerate(months):
                mask = (monthly_returns.index.year == year) & (monthly_returns.index.month == month)
                if mask.any():
                    data[i, j] = monthly_returns[mask].iloc[0]
        
        fig, ax = plt.subplots(figsize=(12, max(3, len(years) * 0.8)))
        
        im = ax.imshow(data, cmap='RdYlGn', aspect='auto', vmin=-10, vmax=10)
        
        # 标注数值
        for i in range(len(years)):
            for j in range(12):
                if not np.isnan(data[i, j]):
                    color = 'white' if abs(data[i, j]) > 5 else 'black'
                    ax.text(j, i, f'{data[i, j]:.1f}%', ha='center', va='center', 
                            fontsize=8, color=color)
        
        ax.set_xticks(range(12))
        ax.set_xticklabels(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                           'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'])
        ax.set_yticks(range(len(years)))
        ax.set_yticklabels(years)
        ax.set_title('Monthly Returns Heatmap (%)', fontsize=12, fontweight='bold')
        
        plt.colorbar(im, ax=ax, shrink=0.8, label='Return %')
        plt.tight_layout()
        fig.savefig(report_dir / 'monthly_returns.png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        logger.debug("月度收益热力图已生成")
    
    def _plot_trade_analysis(self, trades: list, report_dir: Path):
        """绘制交易分析图"""
        if not trades:
            return
            
        df = pd.DataFrame(trades)
        
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        
        # 1. 买卖数量分布
        ax = axes[0, 0]
        buy_trades = df[df['action'] == 'BUY']
        sell_trades = df[df['action'] == 'SELL']
        ax.bar(['Buy', 'Sell'], [len(buy_trades), len(sell_trades)], 
               color=['#4CAF50', '#F44336'], alpha=0.8)
        ax.set_title('Trade Count')
        ax.set_ylabel('Count')
        
        # 2. 成交金额分布
        ax = axes[0, 1]
        amounts = df['amount'].dropna()
        if not amounts.empty:
            ax.hist(amounts / 10000, bins=20, color='#2196F3', alpha=0.7, edgecolor='white')
            ax.set_title('Trade Amount Distribution')
            ax.set_xlabel('Amount (万)')
        
        # 3. 每日交易次数
        ax = axes[1, 0]
        if 'time' in df.columns:
            df['date'] = pd.to_datetime(df['time']).dt.date
            daily_trades = df.groupby('date').size()
            ax.bar(range(len(daily_trades)), daily_trades.values, color='#FF9800', alpha=0.7)
            ax.set_title('Daily Trade Count')
            ax.set_ylabel('Count')
        
        # 4. 各股票交易次数
        ax = axes[1, 1]
        symbol_trades = df.groupby('symbol').size().sort_values(ascending=True)
        colors = plt.cm.Set3(np.linspace(0, 1, len(symbol_trades)))
        ax.barh(symbol_trades.index, symbol_trades.values, color=colors)
        ax.set_title('Trades by Symbol')
        ax.set_xlabel('Count')
        
        plt.suptitle('Trade Analysis', fontsize=14, fontweight='bold')
        plt.tight_layout()
        fig.savefig(report_dir / 'trade_analysis.png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        logger.debug("交易分析图已生成")
    
    def _plot_position_distribution(self, trades: list, report_dir: Path):
        """绘制持仓分布图"""
        if not trades:
            return
            
        df = pd.DataFrame(trades)
        
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
        
        # 各股票持仓市值（用成交金额估算）
        if 'symbol' in df.columns:
            buy_amounts = df[df['action'] == 'BUY'].groupby('symbol')['amount'].sum()
            sell_amounts = df[df['action'] == 'SELL'].groupby('symbol')['amount'].sum()
            net_amounts = buy_amounts - sell_amounts.reindex(buy_amounts.index, fill_value=0)
            net_amounts = net_amounts[net_amounts > 0]
            
            if not net_amounts.empty:
                colors = plt.cm.Paired(np.linspace(0, 1, len(net_amounts)))
                wedges, texts, autotexts = ax1.pie(
                    net_amounts, labels=net_amounts.index,
                    autopct='%1.1f%%', colors=colors,
                    startangle=90
                )
                ax1.set_title('Position Distribution (by Amount)')
        
        # 仓位集中度
        if 'symbol' in df.columns:
            symbol_counts = df['symbol'].value_counts()
            top_n = min(10, len(symbol_counts))
            top_symbols = symbol_counts.head(top_n)
            
            colors = plt.cm.viridis(np.linspace(0.3, 0.9, len(top_symbols)))
            ax2.barh(top_symbols.index[::-1], top_symbols.values[::-1], color=colors)
            ax2.set_title(f'Top {top_n} Most Traded Symbols')
            ax2.set_xlabel('Trade Count')
        
        plt.suptitle('Position Analysis', fontsize=14, fontweight='bold')
        plt.tight_layout()
        fig.savefig(report_dir / 'position_distribution.png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        logger.debug("持仓分布图已生成")
    
    def _generate_html_report(
        self, 
        metrics: dict,
        trades: list,
        portfolio_history: list,
        strategy_name: str,
        report_dir: Path,
        images: list
    ):
        """生成 HTML 报告"""
        
        # 交易记录表格
        trades_html = ""
        if trades:
            trades_html = "<table><tr><th>Time</th><th>Action</th><th>Symbol</th><th>Price</th><th>Quantity</th><th>Amount</th></tr>"
            for t in trades[-20:]:  # 最近20笔
                color = "#4CAF50" if t['action'] == 'BUY' else "#F44336"
                trades_html += f"""<tr>
                    <td>{t.get('time', '')}</td>
                    <td style="color:{color};font-weight:bold">{t['action']}</td>
                    <td>{t['symbol']}</td>
                    <td>{t['price']:.2f}</td>
                    <td>{t['quantity']}</td>
                    <td>{t.get('amount', 0):,.0f}</td>
                </tr>"""
            trades_html += "</table>"
        
        # 绩效指标
        metrics_html = f"""
        <div class="metrics-grid">
            <div class="metric-card {'positive' if metrics.get('total_return', 0) > 0 else 'negative'}">
                <div class="metric-label">Total Return</div>
                <div class="metric-value">{metrics.get('total_return', 0):+.2f}%</div>
            </div>
            <div class="metric-card {'positive' if metrics.get('annual_return', 0) > 0 else 'negative'}">
                <div class="metric-label">Annual Return</div>
                <div class="metric-value">{metrics.get('annual_return', 0):+.2f}%</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Sharpe Ratio</div>
                <div class="metric-value">{metrics.get('sharpe_ratio', 0):.2f}</div>
            </div>
            <div class="metric-card negative">
                <div class="metric-label">Max Drawdown</div>
                <div class="metric-value">{metrics.get('max_drawdown', 0):.2f}%</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Win Rate</div>
                <div class="metric-value">{metrics.get('win_rate', 0):.1f}%</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Total Trades</div>
                <div class="metric-value">{metrics.get('total_trades', 0)}</div>
            </div>
        </div>
        """
        
        # 图片 HTML
        images_html = ""
        for img in images:
            img_path = report_dir / img
            if img_path.exists():
                images_html += f'<div class="chart-container"><img src="{img}" alt="{img}"></div>\n'
        
        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Backtest Report - {strategy_name}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: #1a1a2e; color: #eee; padding: 20px;
        }}
        .header {{
            text-align: center; padding: 30px 0;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            border-radius: 12px; margin-bottom: 30px;
        }}
        .header h1 {{ font-size: 2em; margin-bottom: 10px; }}
        .header .subtitle {{ opacity: 0.8; }}
        .metrics-grid {{
            display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
            gap: 15px; margin-bottom: 30px;
        }}
        .metric-card {{
            background: #16213e; border-radius: 10px; padding: 20px; text-align: center;
            border: 1px solid #333;
        }}
        .metric-card.positive {{ border-color: #4CAF50; }}
        .metric-card.negative {{ border-color: #F44336; }}
        .metric-label {{ font-size: 0.9em; color: #888; margin-bottom: 8px; }}
        .metric-value {{ font-size: 1.8em; font-weight: bold; }}
        .metric-card.positive .metric-value {{ color: #4CAF50; }}
        .metric-card.negative .metric-value {{ color: #F44336; }}
        .chart-container {{
            background: #16213e; border-radius: 10px; padding: 15px;
            margin-bottom: 20px; text-align: center;
        }}
        .chart-container img {{ max-width: 100%; border-radius: 8px; }}
        table {{ 
            width: 100%; border-collapse: collapse; background: #16213e;
            border-radius: 10px; overflow: hidden;
        }}
        th, td {{ padding: 12px 15px; text-align: left; border-bottom: 1px solid #333; }}
        th {{ background: #0f3460; font-weight: 600; }}
        tr:hover {{ background: #1a1a3e; }}
        .section {{ margin-bottom: 30px; }}
        .section-title {{ 
            font-size: 1.3em; margin-bottom: 15px; padding-bottom: 10px;
            border-bottom: 2px solid #667eea;
        }}
        .footer {{ text-align: center; color: #666; padding: 20px 0; font-size: 0.9em; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>📊 Backtest Report</h1>
        <div class="subtitle">Strategy: {strategy_name} | Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}</div>
    </div>
    
    <div class="section">
        <h2 class="section-title">📈 Performance Metrics</h2>
        {metrics_html}
    </div>
    
    <div class="section">
        <h2 class="section-title">📉 Charts</h2>
        {images_html}
    </div>
    
    <div class="section">
        <h2 class="section-title">📋 Recent Trades</h2>
        {trades_html}
    </div>
    
    <div class="footer">
        Generated by Quant Trading Framework | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
    </div>
</body>
</html>"""
        
        with open(report_dir / 'report.html', 'w', encoding='utf-8') as f:
            f.write(html)
        
        logger.info(f"HTML 报告: {report_dir / 'report.html'}")
