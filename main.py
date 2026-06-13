#!/usr/bin/env python3
"""
量化交易框架 - 启动入口
======================
用法:
    python main.py backtest --strategy dual_ma --symbols 000001 600036
    python main.py live --strategy dual_ma
    python main.py fetch --symbols 000001 --freq daily
"""
import sys
import click
from pathlib import Path
from loguru import logger

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from core.engine import TradingEngine
from strategy.trend.dual_ma import DualMAStrategy
from strategy.momentum.rsi_macd import RSIMACDStrategy
from strategy.rotation.etf_rotation import ETFRotationStrategy


# 策略注册表
STRATEGIES = {
    'dual_ma': DualMAStrategy,
    'rsi_macd': RSIMACDStrategy,
    'etf_rotation': ETFRotationStrategy,
}


@click.group()
@click.option('--config', '-c', default='config/settings.yaml', help='配置文件路径')
@click.pass_context
def cli(ctx, config):
    """🚀 量化交易框架"""
    ctx.ensure_object(dict)
    ctx.obj['config'] = config


@cli.command()
@click.option('--strategy', '-s', required=True, type=click.Choice(list(STRATEGIES.keys())), help='策略名称')
@click.option('--symbols', '-sym', multiple=True, help='股票代码（可多个）')
@click.option('--freq', '-f', default='daily', help='频率: daily/5min/15min/30min/60min')
@click.option('--start', default='20240101', help='开始日期 YYYYMMDD')
@click.option('--end', default='', help='结束日期 YYYYMMDD')
@click.option('--capital', '-cap', default=1000000, type=int, help='初始资金')
@click.option('--no-cache', is_flag=True, help='不使用缓存')
@click.pass_context
def backtest(ctx, strategy, symbols, freq, start, end, capital, no_cache):
    """📊 运行回测"""
    # 默认股票
    if not symbols:
        symbols = ['000001', '600036', '601318']
        click.echo(f"使用默认股票: {symbols}")
    
    # 初始化引擎
    engine = TradingEngine(ctx.obj['config'])
    
    # 设置资金
    engine.config['backtest'] = engine.config.get('backtest', {})
    engine.config['backtest']['initial_capital'] = capital
    
    # 拉取数据
    click.echo(f"\n📥 拉取数据...")
    data = engine.fetch_data(
        symbols=list(symbols),
        freq=freq,
        start_date=start,
        end_date=end,
        use_cache=not no_cache
    )
    
    if not data:
        click.echo("❌ 无数据，退出")
        return
    
    # 创建策略
    strategy_class = STRATEGIES[strategy]
    strategy_instance = strategy_class()
    engine.set_strategy(strategy_instance)
    
    # 运行回测
    click.echo(f"\n🏃 运行回测...")
    click.echo(f"策略: {strategy}")
    click.echo(f"股票: {list(data.keys())}")
    click.echo(f"频率: {freq}")
    click.echo(f"资金: {capital:,.0f}")
    
    results = engine.run_backtest(data)
    
    # 输出结果
    metrics = results.get('metrics', {})
    click.echo(f"\n{'='*50}")
    click.echo(f"📊 回测完成!")
    click.echo(f"{'='*50}")
    click.echo(f"总收益: {metrics.get('total_return', 0):+.2f}%")
    click.echo(f"年化收益: {metrics.get('annual_return', 0):+.2f}%")
    click.echo(f"夏普比率: {metrics.get('sharpe_ratio', 0):.2f}")
    click.echo(f"最大回撤: {metrics.get('max_drawdown', 0):.2f}%")
    click.echo(f"胜率: {metrics.get('win_rate', 0):.1f}%")
    click.echo(f"交易次数: {metrics.get('total_trades', 0)}")
    click.echo(f"耗时: {results.get('elapsed_seconds', 0):.2f}秒")


@cli.command()
@click.option('--strategy', '-s', required=True, type=click.Choice(list(STRATEGIES.keys())), help='策略名称')
@click.option('--symbols', '-sym', multiple=True, help='股票代码')
@click.pass_context
def live(ctx, strategy, symbols):
    """🔴 启动实盘交易"""
    engine = TradingEngine(ctx.obj['config'])
    
    if engine.mode != 'live':
        click.echo("⚠️ 当前配置非实盘模式，请修改 config/settings.yaml 中 mode: live")
        return
    
    # 创建策略
    strategy_class = STRATEGIES[strategy]
    strategy_instance = strategy_class()
    engine.set_strategy(strategy_instance)
    
    # 启动实盘
    engine.start_live()
    
    click.echo("\n按 Ctrl+C 停止交易...")
    try:
        import time
        while engine._running:
            time.sleep(1)
    except KeyboardInterrupt:
        engine.stop_live()


@cli.command()
@click.option('--symbols', '-sym', multiple=True, help='股票代码')
@click.option('--freq', '-f', default='daily', help='频率')
@click.option('--start', default='20240101', help='开始日期')
@click.option('--end', default='', help='结束日期')
@click.pass_context
def fetch(ctx, symbols, freq, start, end):
    """📥 拉取数据"""
    engine = TradingEngine(ctx.obj['config'])
    
    if not symbols:
        symbols = ['000001']
    
    click.echo(f"拉取数据: {symbols}")
    data = engine.fetch_data(
        symbols=list(symbols),
        freq=freq,
        start_date=start,
        end_date=end,
        use_cache=False
    )
    
    click.echo(f"✅ 完成: {len(data)} 只股票")


@cli.command()
@click.pass_context
def status(ctx):
    """📊 查看状态"""
    engine = TradingEngine(ctx.obj['config'])
    
    # 数据存储信息
    info = engine.data_storage.get_data_info()
    click.echo(f"\n📦 数据存储:")
    click.echo(f"  文件数: {info['file_count']}")
    click.echo(f"  总大小: {info['total_size_mb']} MB")
    
    # 引擎状态
    status = engine.get_status()
    click.echo(f"\n⚙️ 引擎状态:")
    click.echo(f"  模式: {status['mode']}")
    click.echo(f"  策略: {status['strategy'] or '未设置'}")


@cli.command()
def strategies():
    """📋 列出可用策略"""
    click.echo("\n可用策略:")
    click.echo("=" * 40)
    
    for name, cls in STRATEGIES.items():
        instance = cls()
        click.echo(f"\n📌 {name}")
        click.echo(f"   名称: {instance.name}")
        click.echo(f"   参数: {instance.params}")


if __name__ == '__main__':
    cli()
