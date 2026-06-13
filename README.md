# 🚀 量化交易框架

A股量化交易框架，支持回测 + 实盘（华泰证券）

## 📁 项目结构

```
quant/
├── config/                 # 配置文件
│   └── settings.yaml       # 全局配置（资金/策略/风控/券商）
├── core/                   # 核心引擎
│   ├── engine.py           # 主引擎（调度中心）
│   ├── event_bus.py        # 事件总线（模块间通信）
│   └── logger.py           # 日志系统
├── data/                   # 数据层
│   ├── fetcher.py          # AkShare 数据拉取（日线/分钟线）
│   └── storage.py          # Parquet + SQLite 存储
├── strategy/               # 策略层
│   ├── base.py             # 策略基类（所有策略继承它）
│   ├── trend/              # 趋势策略
│   │   └── dual_ma.py      # 双均线策略
│   ├── momentum/           # 动量策略
│   │   └── rsi_macd.py     # RSI + MACD 策略
│   └── rotation/           # 轮动策略
│       └── etf_rotation.py # ETF 动量轮动
├── backtest/               # 回测引擎
│   ├── engine.py           # 事件驱动回测
│   ├── portfolio.py        # 组合管理（持仓/资金/盈亏）
│   └── metrics.py          # 绩效指标（夏普/回撤/胜率）
├── execution/              # 交易执行
│   ├── base.py             # 执行引擎基类
│   ├── order.py            # 订单管理
│   └── huatai.py           # 华泰证券适配器
├── risk/                   # 风控模块
│   └── manager.py          # 风控引擎（仓位/止损/熔断）
├── scripts/                # 工具脚本
│   └── quick_start.py      # 快速启动
├── main.py                 # CLI 入口
└── requirements.txt        # 依赖清单
```

## 🏃 快速开始

### 1. 安装依赖

```bash
cd quant
pip install -r requirements.txt
```

### 2. 快速回测

```bash
# 使用默认策略和股票回测
python scripts/quick_start.py

# 或使用 CLI
python main.py backtest --strategy dual_ma --symbols 000001 600036 601318
```

### 3. 查看可用策略

```bash
python main.py strategies
```

## 📊 内置策略

### 1. 双均线趋势策略 (dual_ma)
- **原理**: 快线(MA5)上穿慢线(MA20)买入，下穿卖出
- **过滤**: ATR 过滤低波动假信号
- **参数**: fast_period, slow_period, atr_period, atr_multiplier

### 2. RSI + MACD 动量策略 (rsi_macd)
- **原理**: RSI 超卖回升 + MACD 柱转正 → 买入
- **双重确认**: 减少假信号
- **参数**: rsi_period, overbought, oversold, macd_fast/slow/signal

### 3. ETF 动量轮动策略 (etf_rotation)
- **原理**: 选过去 N 天涨幅最大的 Top K 个 ETF 等权买入
- **调仓**: 定期轮动
- **参数**: etf_pool, lookback_days, top_n, rebalance_days

## ⚙️ 配置说明

编辑 `config/settings.yaml`:

```yaml
# 运行模式
mode: backtest  # backtest | paper | live

# 资金
backtest:
  initial_capital: 1000000  # 100万
  commission: 0.0003        # 佣金万三
  stamp_tax: 0.001          # 印花税千一

# 风控
risk:
  position:
    max_single_pct: 0.25    # 单票最大25%
    max_total_pct: 0.80     # 总仓位最大80%
  stoploss:
    type: atr               # fixed | atr | trailing
    atr_multiplier: 2.0
    take_profit_pct: 0.15   # 止盈15%
```

## 🔴 实盘交易（华泰证券）

### 前提条件
1. 安装同花顺客户端
2. 开通华泰证券账户
3. 安装 easytrader: `pip install easytrader`

### 配置
编辑 `config/settings.yaml`:
```yaml
mode: live
execution:
  broker: huatai
  easytrader:
    client: ths
    exe_path: "C:\\同花顺\\hexin.exe"
    account: "你的账号"
    password: "你的密码"
```

### 启动
```bash
python main.py live --strategy dual_ma
```

## 📈 绩效指标

回测会自动计算：
- 总收益 / 年化收益
- 夏普比率 / Sortino / Calmar
- 最大回撤
- 胜率 / 盈亏比
- 超额收益 / 信息比率（有基准时）

## 🔧 自定义策略

继承 `Strategy` 基类：

```python
from strategy.base import Strategy, Signal, SignalType

class MyStrategy(Strategy):
    def __init__(self):
        super().__init__("MyStrategy", {'param1': 10})
    
    def init(self, data):
        # 预计算指标
        pass
    
    def on_bar(self, symbol, bar, current_time):
        # K线更新
        pass
    
    def generate_signals(self, symbol, bar):
        # 生成信号
        if some_condition:
            return Signal(
                symbol=symbol,
                signal_type=SignalType.BUY,
                price=bar['close'],
                quantity=100,
                reason="我的买入理由"
            )
        return None
```

## ⚠️ 注意事项

1. **回测不代表未来** — 历史表现不预示未来收益
2. **实盘有风险** — 建议先用模拟盘验证
3. **分钟数据量大** — 注意存储空间
4. **网络请求有限速** — 拉取大量数据需要时间
5. **华泰实盘依赖同花顺客户端** — 需要在 Windows 上运行
