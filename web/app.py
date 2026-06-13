#!/usr/bin/env python3
"""
量化交易 WebUI - Flask 后端（完整版）
=====================================
"""
import sys
import json
import os
import time
import uuid
import random
from pathlib import Path
from datetime import datetime, timedelta
from threading import Thread, Lock
from flask import Flask, render_template, jsonify, request, send_from_directory
from flask_cors import CORS
from loguru import logger

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.engine import TradingEngine
from strategy.trend.dual_ma import DualMAStrategy
from strategy.momentum.rsi_macd import RSIMACDStrategy
from strategy.rotation.etf_rotation import ETFRotationStrategy
from monitor.dashboard import Dashboard

app = Flask(__name__, static_folder='static', template_folder='templates')
CORS(app)

# ==================== 全局状态 ====================

STRATEGIES_DEF = {
    'dual_ma': {
        'name': '双均线趋势',
        'class': DualMAStrategy,
        'default_params': {'fast_period': 5, 'slow_period': 20, 'atr_period': 14, 'atr_multiplier': 2.0}
    },
    'rsi_macd': {
        'name': 'RSI+MACD动量',
        'class': RSIMACDStrategy,
        'default_params': {'rsi_period': 14, 'overbought': 70, 'oversold': 30, 'macd_fast': 12, 'macd_slow': 26, 'macd_signal': 9}
    },
    'etf_rotation': {
        'name': 'ETF动量轮动',
        'class': ETFRotationStrategy,
        'default_params': {'etf_pool': ['510500', '515050', '513120', '159865', '513100', '159770', '159995', '512660', '159742', '516010'],
                           'lookback_days': 20, 'top_n': 3, 'rebalance_days': 5}
    }
}

STRATEGY_CODE = {}  # 保存用户编辑的策略代码

# 任务状态
tasks = {}
tasks_lock = Lock()

# 模拟交易数据
positions_data = []
orders_data = []
fills_data = []
account_data = {
    'total_value': 1000000,
    'available_cash': 1000000,
    'frozen_cash': 0,
    'market_value': 0,
    'total_pnl': 0,
    'today_pnl': 0,
    'broker': '华泰证券',
    'account_id': 'A12345678',
    'mode': '模拟交易',
    'positions_count': 0,
}
risk_config = {
    'max_single_position_pct': 25,
    'max_total_position_pct': 80,
    'min_cash_pct': 10,
    'daily_stop_loss_pct': 3,
    'max_drawdown_pct': 10,
}
running_strategies = {}  # {key: {status, started_at, ...}}

# 自选股
watchlist = [
    {'code': '000001', 'name': '平安银行', 'market': 'SZ'},
    {'code': '600036', 'name': '招商银行', 'market': 'SH'},
    {'code': '601318', 'name': '中国平安', 'market': 'SH'},
    {'code': '000858', 'name': '五粮液', 'market': 'SZ'},
    {'code': '600519', 'name': '贵州茅台', 'market': 'SH'},
    {'code': '510500', 'name': '中证500ETF', 'market': 'SH'},
    {'code': '515050', 'name': '通信ETF', 'market': 'SH'},
    {'code': '159995', 'name': '芯片ETF', 'market': 'SZ'},
    {'code': '518890', 'name': '黄金ETF', 'market': 'SH'},
    {'code': '563380', 'name': '航空航天ETF', 'market': 'SH'},
]

# 缓存行情数据
price_cache = {}  # {code: {price, change, change_pct, high, low, open, volume, amount, time}}
cache_lock = Lock()


def _gen_price(code):
    """生成模拟行情"""
    seed = sum(ord(c) for c in code)
    random.seed(seed)
    base = random.uniform(5, 200)
    change = random.uniform(-3, 4)
    price = base * (1 + change / 100)
    return {
        'code': code,
        'price': round(price, 2),
        'change': round(price - base, 2),
        'change_pct': round(change, 2),
        'open': round(base * (1 + random.uniform(-0.01, 0.01)), 2),
        'high': round(price * (1 + random.uniform(0, 0.02)), 2),
        'low': round(price * (1 - random.uniform(0, 0.02)), 2),
        'volume': random.randint(500000, 8000000),
        'amount': round(price * random.randint(500000, 8000000), 0),
        'pre_close': round(base, 2),
        'time': datetime.now().strftime('%H:%M:%S'),
    }


def get_price(code):
    """获取股票实时价格"""
    with cache_lock:
        if code in price_cache and (datetime.now() - price_cache[code].get('_ts', datetime.min)).seconds < 5:
            return price_cache[code]
        p = _gen_price(code)
        p['_ts'] = datetime.now()
        price_cache[code] = p
        return p


def gen_kline_data(code, n=120):
    """生成模拟K线数据"""
    random.seed(sum(ord(c) for c in code))
    base = random.uniform(8, 150)
    data = []
    p = base
    for i in range(n):
        d = (datetime.now() - timedelta(days=n - i)).strftime('%Y-%m-%')
        o = round(p, 2)
        c = round(p * (1 + random.gauss(0, 0.015)), 2)
        h = round(max(o, c) * (1 + abs(random.gauss(0, 0.008))), 2)
        l = round(min(o, c) * (1 - abs(random.gauss(0, 0.008))), 2)
        v = random.randint(200000, 6000000)
        data.append({
            'time': (datetime.now() - timedelta(days=n - i)).strftime('%Y-%m-%d'),
            'open': o, 'high': h, 'low': l, 'close': c,
            'volume': v,
        })
        p = c
    return data


def gen_orderbook(code):
    """生成模拟盘口"""
    p = get_price(code)
    base = p['price']
    asks = []
    bids = []
    for i in range(1, 6):
        asks.append({
            'level': i,
            'price': round(base + i * 0.01 * (1 + random.random()), 2),
            'volume': random.randint(200, 8000),
        })
        bids.append({
            'level': i,
            'price': round(base - i * 0.01 * (1 + random.random()), 2),
            'volume': random.randint(200, 8000),
        })
    return {'asks': asks, 'bids': bids, 'spread': round(asks[0]['price'] - bids[0]['price'], 2)}


# ==================== 路由 ====================

@app.route('/')
def index():
    return render_template('index.html')


# ---------- 行情 API ----------

@app.route('/api/watchlist')
def api_watchlist():
    """自选股列表 + 实时价格"""
    result = []
    for s in watchlist:
        p = get_price(s['code'])
        result.append({
            'code': s['code'],
            'name': s['name'],
            'market': s['market'],
            'price': p['price'],
            'change': p['change'],
            'change_pct': p['change_pct'],
            'volume': p['volume'],
            'amount': p['amount'],
            'open': p['open'],
            'high': p['high'],
            'low': p['low'],
            'pre_close': p['pre_close'],
        })
    return jsonify(result)


@app.route('/api/kline/<code>')
def api_kline(code):
    """K线数据"""
    n = int(request.args.get('n', 120))
    data = gen_kline_data(code, n)
    p = get_price(code)
    return jsonify({
        'code': code,
        'name': next((s['name'] for s in watchlist if s['code'] == code), code),
        'price': p['price'],
        'change': p['change'],
        'change_pct': p['change_pct'],
        'klines': data,
    })


@app.route('/api/orderbook/<code>')
def api_orderbook(code):
    """盘口数据"""
    return jsonify(gen_orderbook(code))


@app.route('/api/watchlist/add', methods=['POST'])
def api_watchlist_add():
    """添加自选股"""
    data = request.json
    code = data.get('code', '').strip()
    name = data.get('name', code)
    market = data.get('market', 'SH')
    if any(s['code'] == code for s in watchlist):
        return jsonify({'ok': False, 'msg': '已存在'})
    watchlist.append({'code': code, 'name': name, 'market': market})
    return jsonify({'ok': True})


@app.route('/api/watchlist/remove', methods=['POST'])
def api_watchlist_remove():
    """删除自选股"""
    data = request.json
    code = data.get('code', '')
    global watchlist
    watchlist = [s for s in watchlist if s['code'] != code]
    return jsonify({'ok': True})


# ---------- 交易 API ----------

@app.route('/api/order', methods=['POST'])
def api_submit_order():
    """提交委托"""
    data = request.json
    code = data.get('code', '')
    name = data.get('name', code)
    side = data.get('side', 'BUY')  # BUY / SELL
    price = float(data.get('price', 0))
    quantity = int(data.get('quantity', 0))

    if not code or price <= 0 or quantity <= 0 or quantity % 100 != 0:
        return jsonify({'ok': False, 'msg': '参数错误'}), 400

    total = price * quantity
    if side == 'BUY' and total > account_data['available_cash']:
        return jsonify({'ok': False, 'msg': '可用资金不足'}), 400

    order_id = f"O{datetime.now().strftime('%H%M%S')}{random.randint(1000,9999)}"
    now = datetime.now()

    order = {
        'order_id': order_id,
        'code': code,
        'name': name,
        'side': side,
        'price': price,
        'quantity': quantity,
        'filled_qty': 0,
        'status': '待成交',
        'time': now.strftime('%H:%M:%S'),
        'created_at': now.isoformat(),
    }

    # 模拟即时成交
    fill_qty = quantity
    if side == 'BUY':
        account_data['available_cash'] -= total
        account_data['frozen_cash'] += total

        # 更新持仓
        found = False
        for pos in positions_data:
            if pos['code'] == code:
                old_total = pos['avg_cost'] * pos['quantity']
                pos['quantity'] += quantity
                pos['avg_cost'] = round((old_total + total) / pos['quantity'], 4)
                pos['market_value'] = round(pos['quantity'] * price, 2)
                pos['pnl'] = round((price - pos['avg_cost']) * pos['quantity'], 2)
                found = True
                break
        if not found:
            positions_data.append({
                'code': code,
                'name': name,
                'quantity': quantity,
                'available': 0,  # T+1
                'avg_cost': price,
                'current': price,
                'market_value': round(quantity * price, 2),
                'pnl': 0,
                'pnl_pct': 0,
            })
        account_data['frozen_cash'] -= total
    else:
        # 卖出
        found = False
        for pos in positions_data:
            if pos['code'] == code:
                if pos['available'] < quantity:
                    return jsonify({'ok': False, 'msg': '可用持仓不足'}), 400
                pnl = (price - pos['avg_cost']) * quantity
                pos['quantity'] -= quantity
                pos['available'] -= quantity
                pos['market_value'] = round(pos['quantity'] * price, 2)
                pos['pnl'] = round((price - pos['avg_cost']) * pos['quantity'], 2)
                account_data['available_cash'] += total
                account_data['total_pnl'] += round(pnl, 2)
                account_data['today_pnl'] += round(pnl, 2)
                if pos['quantity'] == 0:
                    positions_data.remove(pos)
                found = True
                break
        if not found:
            return jsonify({'ok': False, 'msg': '无持仓可卖'}), 400

    # 标记成交
    order['status'] = '已成交'
    order['filled_qty'] = quantity
    orders_data.insert(0, order)

    fill = {
        'fill_id': f"F{order_id}",
        'order_id': order_id,
        'code': code,
        'name': name,
        'side': side,
        'price': price,
        'quantity': quantity,
        'amount': round(total, 2),
        'time': now.strftime('%H:%M:%S'),
    }
    fills_data.insert(0, fill)

    # 更新账户汇总
    _update_account_summary()

    return jsonify({'ok': True, 'order_id': order_id, 'msg': f'{"买入" if side == "BUY" else "卖出"}已成交'})


@app.route('/api/order/cancel', methods=['POST'])
def api_cancel_order():
    """撤单"""
    data = request.json
    order_id = data.get('order_id', '')
    for o in orders_data:
        if o['order_id'] == order_id and o['status'] == '待成交':
            o['status'] = '已撤单'
            # 释放冻结资金
            if o['side'] == 'BUY':
                account_data['frozen_cash'] -= o['price'] * o['quantity']
                account_data['available_cash'] += o['price'] * o['quantity']
            return jsonify({'ok': True, 'msg': '撤单成功'})
    return jsonify({'ok': False, 'msg': '委托不存在或已成交'})


def _update_account_summary():
    """更新账户汇总"""
    total_mv = sum(p['market_value'] for p in positions_data)
    total_pnl = sum(p['pnl'] for p in positions_data)
    account_data['market_value'] = round(total_mv, 2)
    account_data['total_value'] = round(account_data['available_cash'] + total_mv, 2)
    account_data['total_pnl'] = round(total_pnl, 2)
    account_data['positions_count'] = len(positions_data)


@app.route('/api/positions')
def api_positions():
    """持仓列表"""
    # 更新现价
    for pos in positions_data:
        p = get_price(pos['code'])
        pos['current'] = p['price']
        pos['market_value'] = round(pos['quantity'] * p['price'], 2)
        pos['pnl'] = round((p['price'] - pos['avg_cost']) * pos['quantity'], 2)
        pos['pnl_pct'] = round((p['price'] - pos['avg_cost']) / pos['avg_cost'] * 100, 2) if pos['avg_cost'] > 0 else 0
    _update_account_summary()
    return jsonify({
        'positions': positions_data,
        'account': account_data,
    })


@app.route('/api/orders')
def api_orders():
    """委托列表"""
    return jsonify({'orders': orders_data[:50]})


@app.route('/api/fills')
def api_fills():
    """成交列表"""
    return jsonify({'fills': fills_data[:50]})


@app.route('/api/account')
def api_account():
    """账户信息"""
    _update_account_summary()
    return jsonify(account_data)


# ---------- 策略 API ----------

@app.route('/api/strategies')
def api_strategies():
    """策略列表"""
    result = {}
    for key, info in STRATEGIES_DEF.items():
        running = running_strategies.get(key, {})
        result[key] = {
            'name': info['name'],
            'params': info['default_params'],
            'status': running.get('status', 'stopped'),
            'started_at': running.get('started_at', None),
        }
    return jsonify(result)


@app.route('/api/strategy/code/<key>')
def api_strategy_code(key):
    """获取策略代码"""
    if key not in STRATEGIES_DEF:
        return jsonify({'error': '未知策略'}), 404
    code = STRATEGY_CODE.get(key, '')
    if not code:
        # 返回默认代码
        code = f"# {STRATEGIES_DEF[key]['name']}\n# 默认代码，可自由编辑\n\nclass Strategy:\n    def __init__(self):\n        pass\n\n    def generate_signal(self, symbol, bar, time):\n        return None\n"
    return jsonify({'key': key, 'name': STRATEGIES_DEF[key]['name'], 'code': code})


@app.route('/api/strategy/code/<key>', methods=['POST'])
def api_strategy_save(key):
    """保存策略代码"""
    if key not in STRATEGIES_DEF:
        return jsonify({'error': '未知策略'}), 404
    data = request.json
    code = data.get('code', '')
    STRATEGY_CODE[key] = code
    return jsonify({'ok': True, 'msg': '保存成功'})


@app.route('/api/strategy/start', methods=['POST'])
def api_strategy_start():
    """启动策略（模拟）"""
    data = request.json
    key = data.get('strategy', '')
    if key not in STRATEGIES_DEF:
        return jsonify({'ok': False, 'msg': '未知策略'})
    running_strategies[key] = {
        'status': 'running',
        'started_at': datetime.now().isoformat(),
    }
    return jsonify({'ok': True, 'msg': f'{STRATEGIES_DEF[key]["name"]} 已启动'})


@app.route('/api/strategy/stop', methods=['POST'])
def api_strategy_stop():
    """停止策略"""
    data = request.json
    key = data.get('strategy', '')
    if key in running_strategies:
        running_strategies[key]['status'] = 'stopped'
    return jsonify({'ok': True, 'msg': '已停止'})


# ---------- 回测 API ----------

@app.route('/api/backtest', methods=['POST'])
def api_run_backtest():
    """启动回测"""
    data = request.json
    strategy_key = data.get('strategy', 'dual_ma')
    symbols = data.get('symbols', ['000001', '600036', '601318'])
    freq = data.get('freq', 'daily')
    start_date = data.get('start_date', '20240101')
    end_date = data.get('end_date', '')
    capital = data.get('capital', 1000000)
    custom_params = data.get('params', {})

    if strategy_key not in STRATEGIES_DEF:
        return jsonify({'error': f'未知策略: {strategy_key}'}), 400

    task_id = str(uuid.uuid4())[:8]
    with tasks_lock:
        tasks[task_id] = {
            'status': 'running',
            'progress': 0,
            'message': '初始化中...',
            'result': None,
            'error': None,
            'started_at': datetime.now().isoformat(),
            'config': {
                'strategy': strategy_key,
                'symbols': symbols,
                'freq': freq,
                'capital': capital,
            }
        }

    def run_task():
        try:
            engine = TradingEngine()
            params = STRATEGIES_DEF[strategy_key]['default_params'].copy()
            params.update(custom_params)

            strategy = STRATEGIES_DEF[strategy_key]['class'](params)
            engine.set_strategy(strategy)
            engine.config['backtest']['initial_capital'] = capital

            tasks[task_id]['progress'] = 10
            tasks[task_id]['message'] = '拉取数据中...'

            try:
                data_dict = engine.fetch_data(symbols, 'daily', start_date, end_date, use_cache=True)
            except Exception:
                data_dict = {}

            if not data_dict:
                import pandas as pd
                import numpy as np
                tasks[task_id]['message'] = '使用模拟数据...'
                data_dict = {}
                for sym in symbols:
                    np.random.seed(hash(sym) % 10000)
                    dates = pd.date_range(end=datetime.now(), periods=500, freq='B')
                    prices = [10.0]
                    for _ in range(499):
                        prices.append(prices[-1] * (1 + np.random.normal(0.0003, 0.018)))
                    prices = np.array(prices)
                    df = pd.DataFrame({
                        'open': prices * (1 + np.random.normal(0, 0.004, 500)),
                        'high': prices * (1 + np.abs(np.random.normal(0, 0.008, 500))),
                        'low': prices * (1 - np.abs(np.random.normal(0, 0.008, 500))),
                        'close': prices,
                        'volume': np.random.randint(50000, 3000000, 500).astype(float),
                        'amount': prices * np.random.randint(50000, 3000000, 500),
                        'symbol': sym,
                        'freq': 'daily',
                    }, index=dates)
                    df.index.name = 'date'
                    data_dict[sym] = df

            tasks[task_id]['progress'] = 40
            tasks[task_id]['message'] = '回测运行中...'

            results = engine.run_backtest(data_dict)
            tasks[task_id]['progress'] = 80
            tasks[task_id]['message'] = '生成报告...'

            dashboard = Dashboard(output_dir=f"./output/task_{task_id}")
            report_dir = dashboard.generate_report(results=results, strategy_name=strategy_key, save_html=True)

            metrics = results.get('metrics', {})
            trades = results.get('trades', [])
            portfolio = results.get('portfolio_history', [])

            with tasks_lock:
                tasks[task_id]['progress'] = 100
                tasks[task_id]['status'] = 'done'
                tasks[task_id]['message'] = '完成'
                tasks[task_id]['result'] = {
                    'metrics': metrics,
                    'trades': trades[-50:],
                    'portfolio_history': [
                        {'time': str(p['time']), 'total_value': p['total_value'], 'cash': p['cash']}
                        for p in portfolio[::max(1, len(portfolio) // 200)]
                    ],
                    'report_dir': report_dir,
                    'elapsed': results.get('elapsed_seconds', 0),
                    'data_points': len(portfolio),
                }

        except Exception as e:
            import traceback
            with tasks_lock:
                tasks[task_id]['status'] = 'error'
                tasks[task_id]['error'] = str(e)
                tasks[task_id]['traceback'] = traceback.format_exc()
            logger.error(f"回测任务失败: {e}")

    thread = Thread(target=run_task, daemon=True)
    thread.start()
    return jsonify({'task_id': task_id})


@app.route('/api/task/<task_id>')
def api_task(task_id):
    """查询任务状态"""
    with tasks_lock:
        if task_id not in tasks:
            return jsonify({'error': '任务不存在'}), 404
        return jsonify(tasks[task_id])


@app.route('/api/report/<task_id>')
def api_report(task_id):
    """获取回测报告"""
    with tasks_lock:
        if task_id not in tasks:
            return jsonify({'error': '任务不存在'}), 404
        task = tasks[task_id]

    if task['status'] != 'done':
        return jsonify({'error': '任务未完成'}), 400

    result = task.get('result', {})
    report_dir = result.get('report_dir', '')

    images = {}
    if report_dir:
        for img_name in ['equity_curve.png', 'drawdown.png', 'monthly_returns.png',
                         'trade_analysis.png', 'position_distribution.png']:
            img_path = Path(report_dir) / img_name
            if img_path.exists():
                images[img_name] = f'/api/image/{task_id}/{img_name}'

    return jsonify({
        'metrics': result.get('metrics', {}),
        'trades': result.get('trades', []),
        'portfolio_history': result.get('portfolio_history', []),
        'images': images,
        'elapsed': result.get('elapsed', 0),
    })


@app.route('/api/image/<task_id>/<filename>')
def api_image(task_id, filename):
    """获取图片"""
    with tasks_lock:
        task = tasks.get(task_id)
    if not task:
        return '', 404
    result = task.get('result', {})
    report_dir = result.get('report_dir', '')
    if report_dir:
        return send_from_directory(report_dir, filename)
    return '', 404


@app.route('/api/tasks')
def api_tasks():
    """任务列表"""
    with tasks_lock:
        result = {}
        for tid, t in tasks.items():
            result[tid] = {
                'status': t['status'],
                'progress': t['progress'],
                'message': t['message'],
                'started_at': t['started_at'],
                'config': t.get('config', {}),
            }
    return jsonify(result)


# ---------- 风控 API ----------

@app.route('/api/risk/config')
def api_risk_config():
    """风控配置"""
    return jsonify(risk_config)


@app.route('/api/risk/monitor')
def api_risk_monitor():
    """风控监控数据"""
    today_pnl = account_data.get('today_pnl', 0)
    total_value = account_data.get('total_value', 1000000)
    total_pnl_pct = (account_data.get('total_pnl', 0) / total_value * 100) if total_value > 0 else 0

    # 止损监控
    stop_monitor = []
    for pos in positions_data:
        stop_price = round(pos['avg_cost'] * 0.92, 2)  # 8% 止损
        pnl_pct = pos.get('pnl_pct', 0)
        status = '正常'
        if pnl_pct <= -5:
            status = '预警'
        if pos['current'] <= stop_price:
            status = '触发止损'
        stop_monitor.append({
            'code': pos['code'],
            'name': pos['name'],
            'cost': pos['avg_cost'],
            'current': pos['current'],
            'pnl_pct': pnl_pct,
            'stop_price': stop_price,
            'status': status,
        })

    # 仓位分布
    position_pcts = []
    for pos in positions_data:
        pct = (pos['market_value'] / total_value * 100) if total_value > 0 else 0
        position_pcts.append({
            'code': pos['code'],
            'name': pos['name'],
            'pct': round(pct, 2),
            'value': pos['market_value'],
        })
    cash_pct = round((account_data['available_cash'] / total_value * 100) if total_value > 0 else 100, 2)
    position_pcts.append({'code': 'CASH', 'name': '现金', 'pct': cash_pct, 'value': account_data['available_cash']})

    return jsonify({
        'config': risk_config,
        'today_pnl': today_pnl,
        'today_trades': len([f for f in fills_data if f.get('time', '').startswith(datetime.now().strftime('%H'))]),
        'current_drawdown': round(abs(min(0, total_pnl_pct)), 2),
        'circuit_breaker': '正常',
        'stop_monitor': stop_monitor,
        'position_distribution': position_pcts,
    })


@app.route('/api/risk/config', methods=['POST'])
def api_risk_config_update():
    """更新风控配置"""
    data = request.json
    risk_config.update(data)
    return jsonify({'ok': True, 'msg': '风控配置已更新'})


# ==================== 启动 ====================

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8501, debug=False)
