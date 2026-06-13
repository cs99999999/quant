/**
 * QuantX Terminal — Full QMT Replica JS
 */

// ==================== Clock ====================
function tickClock() {
  const el = document.getElementById('clock');
  const sb = document.getElementById('sbTime');
  const now = new Date();
  const t = now.toLocaleTimeString('zh-CN', { hour12: false });
  if (el) el.textContent = t;
  if (sb) sb.textContent = t;
}
setInterval(tickClock, 1000);
tickClock();

// ==================== API Helper ====================
async function api(url, opts = {}) {
  try {
    const r = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...opts, body: opts.body ? JSON.stringify(opts.body) : undefined });
    return await r.json();
  } catch (e) { console.error('API:', url, e); return null; }
}

function toast(msg, type = 'info') {
  const c = document.getElementById('toastContainer');
  const d = document.createElement('div');
  d.className = 'toast ' + type;
  d.textContent = msg;
  c.appendChild(d);
  setTimeout(() => { d.style.opacity = '0'; setTimeout(() => d.remove(), 300); }, 2500);
}

// ==================== View Switching ====================
let currentView = 'market';

function switchView(v) {
  currentView = v;
  document.querySelectorAll('.sidebar-item').forEach(el => el.classList.toggle('active', el.dataset.view === v));
  document.querySelectorAll('.view').forEach(el => el.classList.toggle('active', el.id === 'view-' + v));
  if (v === 'market') { loadWatchlist(); loadKline(); }
  if (v === 'trade') loadTradeData();
  if (v === 'strategy') loadStrategies();
  if (v === 'backtest') { updateBtParams(); loadTaskList(); }
  if (v === 'risk') loadRiskData();
}

function showPanel(v) { switchView(v); }

// ==================== Search ====================
function onSearch(q) {
  const dd = document.getElementById('searchDropdown');
  if (!q.trim()) { dd.classList.add('hidden'); return; }
  // Filter watchlist
  const matches = watchlistData.filter(s => s.code.includes(q) || s.name.includes(q));
  if (matches.length === 0) { dd.classList.add('hidden'); return; }
  dd.innerHTML = matches.slice(0, 8).map(s =>
    `<div class="sd-item" onclick="selectStock('${s.code}');document.getElementById('searchDropdown').classList.add('hidden');document.getElementById('searchInput').value=''">
      <span class="sd-code">${s.code}</span><span>${s.name}</span>
    </div>`
  ).join('');
  dd.classList.remove('hidden');
}
document.addEventListener('click', e => {
  if (!e.target.closest('.search-box') && !e.target.closest('.search-dropdown'))
    document.getElementById('searchDropdown').classList.add('hidden');
});

// ==================== Watchlist ====================
let watchlistData = [];
let selectedCode = '000001';
let currentChartType = 'intraday';

async function loadWatchlist() {
  const d = await api('/api/watchlist');
  if (!d) return;
  watchlistData = d;
  renderWatchlist();
}

function renderWatchlist(filter = '') {
  const wrap = document.getElementById('watchlistWrap');
  if (!wrap) return;
  let data = watchlistData;
  if (filter) data = data.filter(s => s.code.includes(filter) || s.name.includes(filter));

  let html = `<table class="dt"><thead><tr>
    <th>代码</th><th>名称</th><th>最新</th><th>涨跌</th><th>涨跌%</th><th>成交量</th><th>成交额</th>
  </tr></thead><tbody>`;

  for (const s of data) {
    const sel = s.code === selectedCode ? ' selected' : '';
    const cls = s.change_pct >= 0 ? 'profit' : 'loss';
    html += `<tr class="wl-row${sel}" onclick="selectStock('${s.code}')">
      <td class="${cls}">${s.code}</td><td>${s.name}</td>
      <td class="${cls}">${s.price.toFixed(2)}</td>
      <td class="${cls}">${s.change >= 0 ? '+' : ''}${s.change.toFixed(2)}</td>
      <td class="${cls}">${s.change_pct >= 0 ? '+' : ''}${s.change_pct.toFixed(2)}%</td>
      <td>${(s.volume / 10000).toFixed(0)}万</td>
      <td>${(s.amount / 100000000).toFixed(2)}亿</td>
    </tr>`;
  }
  html += '</tbody></table>';
  wrap.innerHTML = html;
}

function filterWatchlist(v) { renderWatchlist(v); }

async function selectStock(code) {
  selectedCode = code;
  renderWatchlist();
  await loadKline();
  renderOrderbook();
  const s = watchlistData.find(x => x.code === code);
  if (s) {
    document.getElementById('orderPrice').value = s.price.toFixed(2);
    document.getElementById('sbStock').textContent = s.code + ' ' + s.name;
    document.getElementById('sbPrice').textContent = s.price.toFixed(2);
    const sbChg = document.getElementById('sbChg');
    sbChg.textContent = (s.change_pct >= 0 ? '+' : '') + s.change_pct.toFixed(2) + '%';
    sbChg.className = 'sb-item ' + (s.change_pct >= 0 ? 'profit' : 'loss');
    updAmount();
  }
}

function addWatchlistPrompt() {
  const code = prompt('输入股票代码：');
  if (code) {
    api('/api/watchlist/add', { method: 'POST', body: { code: code.trim() } }).then(r => {
      if (r && r.ok) { toast('已添加', 'success'); loadWatchlist(); }
      else toast(r ? r.msg : '添加失败', 'error');
    });
  }
}

// ==================== K-line / Intraday Chart ====================
let mainChart = null;

async function loadKline() {
  const url = currentChartType === 'intraday'
    ? `/api/kline/${selectedCode}?n=1`
    : `/api/kline/${selectedCode}?n=120`;
  const d = await api(url);
  if (!d) return;
  document.getElementById('chartCode').textContent = d.code;
  document.getElementById('chartName').textContent = d.name;
  document.getElementById('chartPrice').textContent = d.price.toFixed(2);
  const chg = document.getElementById('chartChg');
  chg.textContent = (d.change >= 0 ? '+' : '') + d.change.toFixed(2) + ' (' + (d.change_pct >= 0 ? '+' : '') + d.change_pct.toFixed(2) + '%)';
  chg.className = 'cs-chg ' + (d.change_pct >= 0 ? 'profit' : 'loss');
  drawChart(d);
}

function switchChart(type) {
  currentChartType = type;
  document.querySelectorAll('.chart-tab').forEach(t => t.classList.toggle('active', t.dataset.chart === type));
  loadKline();
}

function switchIndicator(ind) {
  document.querySelectorAll('.ind-btn').forEach(b => b.classList.toggle('active', b.dataset.ind === ind));
}

function drawChart(d) {
  const canvas = document.getElementById('mainChart');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (mainChart) mainChart.destroy();

  const klines = d.klines || [];
  const n = currentChartType === 'intraday' ? 240 : klines.length;
  let labels, closes, volumes, colors;

  if (currentChartType === 'intraday' && klines.length <= 1) {
    // 生成分时数据
    labels = []; closes = []; volumes = []; colors = [];
    const base = d.price * 0.995;
    for (let i = 0; i < 240; i++) {
      const m = Math.floor(i / 2) + 9 * 60 + 30;
      const hh = Math.floor(m / 60);
      const mm = m % 60;
      if (hh < 9 || (hh === 9 && mm < 30) || hh >= 12) continue;
      labels.push(`${hh}:${String(mm).padStart(2, '0')}`);
      const p = base + (Math.random() - 0.48) * d.price * 0.003 * Math.sqrt(i / 10);
      closes.push(p);
      volumes.push(Math.floor(Math.random() * 50000 + 5000));
      colors.push(i === 0 ? '#00cc8833' : p >= closes[Math.max(0, i - 1)] ? '#00c85333' : '#ff3d5733');
    }
  } else {
    labels = klines.map(k => k.time.slice(5));
    closes = klines.map(k => k.close);
    volumes = klines.map(k => k.volume);
    colors = klines.map((k, i) => i === 0 ? '#00cc8833' : k.close >= klines[Math.max(0, i - 1)].close ? '#00c85333' : '#ff3d5733');
  }

  mainChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [
        { label: 'Price', data: closes, borderColor: '#00cc88', borderWidth: 1.2, pointRadius: 0, tension: 0, fill: false, yAxisID: 'y' },
        { label: 'Vol', data: volumes, type: 'bar', backgroundColor: colors, borderWidth: 0, yAxisID: 'y1' }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { intersect: false, mode: 'index' },
      plugins: { legend: { display: false }, tooltip: { backgroundColor: '#111827ee', borderColor: '#2a3a50', borderWidth: 1, titleFont: { family: 'Noto Sans SC', size: 10 }, bodyFont: { family: 'JetBrains Mono', size: 10 }, padding: 8, callbacks: { label: c => c.datasetIndex === 0 ? `收盘: ${c.parsed.y.toFixed(2)}` : `量: ${(c.parsed.y / 10000).toFixed(0)}万` } } },
      scales: {
        x: { grid: { color: '#1a253630', drawBorder: false }, ticks: { color: '#3a4a5c', font: { family: 'JetBrains Mono', size: 8 }, maxTicksLimit: 12 } },
        y: { position: 'right', grid: { color: '#1a253630', drawBorder: false }, ticks: { color: '#556677', font: { family: 'JetBrains Mono', size: 9 } } },
        y1: { position: 'left', grid: { display: false }, ticks: { display: false }, max: Math.max(...volumes) * 5 }
      }
    }
  });
}

// ==================== Orderbook ====================
async function renderOrderbook() {
  const d = await api(`/api/orderbook/${selectedCode}`);
  if (!d) return;
  const maxV = Math.max(...d.asks.map(a => a.volume), ...d.bids.map(b => b.volume), 1);

  document.getElementById('obAsks').innerHTML = d.asks.slice().reverse().map(a =>
    `<div class="ob-row ask"><span class="ob-lv">卖${a.level}</span><span class="ob-px">${a.price.toFixed(2)}</span><span class="ob-vl">${a.volume}</span><div class="ob-bar" style="width:${a.volume / maxV * 100}%"></div></div>`
  ).join('');

  document.getElementById('obBids').innerHTML = d.bids.map(b =>
    `<div class="ob-row bid"><span class="ob-lv">买${b.level}</span><span class="ob-px">${b.price.toFixed(2)}</span><span class="ob-vl">${b.volume}</span><div class="ob-bar" style="width:${b.volume / maxV * 100}%"></div></div>`
  ).join('');

  document.getElementById('obSpread').textContent = d.spread.toFixed(2);
}

// ==================== Quick Trade ====================
function adjPrice(d) { const el = document.getElementById('orderPrice'); el.value = (parseFloat(el.value) + d).toFixed(2); updAmount(); }
function adjQty(d) { const el = document.getElementById('orderQty'); el.value = Math.max(100, parseInt(el.value) + d); updAmount(); }
function updAmount() {
  const p = parseFloat(document.getElementById('orderPrice').value) || 0;
  const q = parseInt(document.getElementById('orderQty').value) || 0;
  document.getElementById('orderAmount').textContent = '¥' + (p * q).toLocaleString('zh-CN');
}
document.getElementById('orderPrice')?.addEventListener('input', updAmount);
document.getElementById('orderQty')?.addEventListener('input', updAmount);

async function submitOrder(side) {
  const price = parseFloat(document.getElementById('orderPrice').value);
  const qty = parseInt(document.getElementById('orderQty').value);
  if (!price || !qty || qty % 100 !== 0) return toast('请输入有效价格和数量（100整数倍）', 'error');
  const s = watchlistData.find(x => x.code === selectedCode);
  const r = await api('/api/order', { method: 'POST', body: { code: selectedCode, name: s ? s.name : selectedCode, side, price, quantity: qty } });
  if (r && r.ok) { toast(r.msg, 'success'); loadPositions(); loadOrders(); loadFills(); }
  else toast(r ? r.msg : '下单失败', 'error');
}

// ==================== Positions / Orders / Fills ====================
async function loadPositions() {
  const d = await api('/api/positions');
  if (!d) return;
  const { positions, account } = d;

  // Market view - fund table
  const tbody = document.querySelector('#positionsTable tbody');
  if (tbody) {
    if (positions.length === 0) { tbody.innerHTML = '<tr><td colspan="10" class="empty-row">暂无持仓</td></tr>'; }
    else {
      tbody.innerHTML = positions.map(p => {
        const cls = p.pnl >= 0 ? 'profit' : 'loss';
        return `<tr ondblclick="quickSell('${p.code}','${p.name}',${p.available || 0},${p.current})">
          <td>${p.code}</td><td>${p.name}</td><td>${p.quantity.toLocaleString()}</td><td>${(p.available || 0).toLocaleString()}</td>
          <td>${p.avg_cost.toFixed(2)}</td><td class="${cls}">${p.current.toFixed(2)}</td>
          <td class="${cls}">${p.pnl >= 0 ? '+' : ''}${p.pnl.toFixed(0)}</td><td class="${cls}">${p.pnl_pct.toFixed(2)}%</td>
          <td>${p.market_value.toLocaleString()}</td>
          <td><button class="tag sell" onclick="quickSell('${p.code}','${p.name}',${p.available || 0},${p.current})">卖出</button></td>
        </tr>`;
      }).join('');
    }
  }

  // Fund summary
  const fs = document.getElementById('fundSummary');
  if (fs) {
    fs.innerHTML = `
      <div class="fs-item"><span class="fs-label">总资产</span><span class="fs-val">¥${account.total_value.toLocaleString()}</span></div>
      <div class="fs-item"><span class="fs-label">可用资金</span><span class="fs-val">¥${account.available_cash.toLocaleString()}</span></div>
      <div class="fs-item"><span class="fs-label">持仓市值</span><span class="fs-val">¥${account.market_value.toLocaleString()}</span></div>
      <div class="fs-item"><span class="fs-label">总盈亏</span><span class="fs-val ${account.total_pnl >= 0 ? 'profit' : 'loss'}">${account.total_pnl >= 0 ? '+' : ''}¥${Math.abs(account.total_pnl).toLocaleString()}</span></div>`;
  }

  // Fund sidebar
  setText('fTotal', '¥' + account.total_value.toLocaleString());
  setText('fAvail', '¥' + account.available_cash.toLocaleString());
  setText('fFrozen', '¥' + (account.frozen_cash || 0).toLocaleString());
  setText('fMktVal', '¥' + account.market_value.toLocaleString());
  const pnlEl = document.getElementById('fPnl');
  if (pnlEl) { pnlEl.textContent = (account.total_pnl >= 0 ? '+' : '') + '¥' + Math.abs(account.total_pnl).toLocaleString(); pnlEl.className = 'text-mono ' + (account.total_pnl >= 0 ? 'profit' : 'loss'); }
  const tpnl = document.getElementById('fTodayPnl');
  if (tpnl) { tpnl.textContent = (account.today_pnl >= 0 ? '+' : '') + '¥' + Math.abs(account.today_pnl).toLocaleString(); tpnl.className = 'text-mono ' + (account.today_pnl >= 0 ? 'profit' : 'loss'); }

  // Trade view
  const tPosTbody = document.querySelector('#tradePosTable tbody');
  if (tPosTbody) {
    if (positions.length === 0) { tPosTbody.innerHTML = '<tr><td colspan="9" class="empty-row">暂无持仓</td></tr>'; }
    else {
      tPosTbody.innerHTML = positions.map(p => {
        const cls = p.pnl >= 0 ? 'profit' : 'loss';
        return `<tr ondblclick="quickSell('${p.code}','${p.name}',${p.available || 0},${p.current})">
          <td>${p.code}</td><td>${p.name}</td><td>${p.quantity.toLocaleString()}</td><td>${(p.available || 0).toLocaleString()}</td>
          <td>${p.avg_cost.toFixed(2)}</td><td class="${cls}">${p.current.toFixed(2)}</td>
          <td class="${cls}">${p.pnl >= 0 ? '+' : ''}${p.pnl.toFixed(0)}</td><td class="${cls}">${p.pnl_pct.toFixed(2)}%</td>
          <td>${p.market_value.toLocaleString()}</td></tr>`;
      }).join('');
    }
  }

  // Trade view - available cash
  setText('tCash', '¥' + account.available_cash.toLocaleString());
}

async function loadOrders() {
  const d = await api('/api/orders');
  if (!d) return;
  const fill = (tableId, data, cols) => {
    const tbody = document.querySelector(`#${tableId} tbody`);
    if (!tbody) return;
    if (!data.length) { tbody.innerHTML = `<tr><td colspan="${cols}" class="empty-row">暂无记录</td></tr>`; return; }
    return data;
  };

  // Market view orders
  const oTbody = document.querySelector('#ordersTable tbody');
  if (oTbody) {
    if (d.orders.length === 0) { oTbody.innerHTML = '<tr><td colspan="10" class="empty-row">暂无委托</td></tr>'; }
    else {
      oTbody.innerHTML = d.orders.slice(0, 30).map(o => {
        const sc = o.side === 'BUY' ? 'buy' : 'sell';
        const st = o.status === '已成交' ? 'filled' : o.status === '已撤单' ? 'cancelled' : 'pending';
        return `<tr>
          <td>${o.time}</td><td>${o.order_id}</td><td>${o.code}</td><td>${o.name}</td>
          <td><span class="tag ${sc}">${o.side === 'BUY' ? '买' : '卖'}</span></td>
          <td>${o.price.toFixed(2)}</td><td>${o.quantity}</td><td>${o.filled_qty || 0}</td>
          <td><span class="tag ${st}">${o.status}</span></td>
          <td>${o.status === '待成交' ? `<button class="tag sell" onclick="cancelOrder('${o.order_id}')">撤单</button>` : ''}</td>
        </tr>`;
      }).join('');
    }
  }

  // Trade view orders
  const tOtbody = document.querySelector('#tradeOrdTable tbody');
  if (tOtbody) {
    if (d.orders.length === 0) { tOtbody.innerHTML = '<tr><td colspan="8" class="empty-row">暂无委托</td></tr>'; }
    else {
      tOtbody.innerHTML = d.orders.slice(0, 30).map(o => {
        const sc = o.side === 'BUY' ? 'buy' : 'sell';
        const st = o.status === '已成交' ? 'filled' : o.status === '已撤单' ? 'cancelled' : 'pending';
        return `<tr>
          <td>${o.time}</td><td>${o.code}</td>
          <td><span class="tag ${sc}">${o.side === 'BUY' ? '买' : '卖'}</span></td>
          <td>${o.price.toFixed(2)}</td><td>${o.quantity}</td><td>${o.filled_qty || 0}</td>
          <td><span class="tag ${st}">${o.status}</span></td>
          <td>${o.status === '待成交' ? `<button class="tag sell" onclick="cancelOrder('${o.order_id}')">撤单</button>` : ''}</td>
        </tr>`;
      }).join('');
    }
  }
}

async function loadFills() {
  const d = await api('/api/fills');
  if (!d) return;

  const fTbody = document.querySelector('#fillsTable tbody');
  if (fTbody) {
    if (d.fills.length === 0) { fTbody.innerHTML = '<tr><td colspan="9" class="empty-row">暂无成交</td></tr>'; }
    else {
      fTbody.innerHTML = d.fills.slice(0, 30).map(f => {
        const sc = f.side === 'BUY' ? 'buy' : 'sell';
        return `<tr>
          <td>${f.time}</td><td>${f.fill_id}</td><td>${f.code}</td><td>${f.name}</td>
          <td><span class="tag ${sc}">${f.side === 'BUY' ? '买' : '卖'}</span></td>
          <td>${f.price.toFixed(2)}</td><td>${f.quantity}</td><td>¥${f.amount.toLocaleString()}</td>
          <td>¥${(f.amount * 0.00025).toFixed(2)}</td></tr>`;
      }).join('');
    }
  }

  const tFtbody = document.querySelector('#tradeFillTable tbody');
  if (tFtbody) {
    if (d.fills.length === 0) { tFtbody.innerHTML = '<tr><td colspan="6" class="empty-row">暂无成交</td></tr>'; }
    else {
      tFtbody.innerHTML = d.fills.slice(0, 30).map(f => {
        const sc = f.side === 'BUY' ? 'buy' : 'sell';
        return `<tr>
          <td>${f.time}</td><td>${f.code}</td>
          <td><span class="tag ${sc}">${f.side === 'BUY' ? '买' : '卖'}</span></td>
          <td>${f.price.toFixed(2)}</td><td>${f.quantity}</td><td>¥${f.amount.toLocaleString()}</td></tr>`;
      }).join('');
    }
  }
}

async function cancelOrder(orderId) {
  const r = await api('/api/order/cancel', { method: 'POST', body: { order_id: orderId } });
  if (r && r.ok) { toast('撤单成功', 'success'); loadOrders(); }
  else toast(r ? r.msg : '撤单失败', 'error');
}

function quickSell(code, name, avail, price) {
  document.getElementById('tCode').value = code;
  document.getElementById('tName').textContent = name;
  document.getElementById('tPrice').value = price.toFixed(2);
  document.getElementById('tQty').value = avail;
  document.getElementById('tAvailQty').textContent = avail;
  switchTradeSide('sell');
  updTradeAmount();
  if (currentView !== 'trade') switchView('trade');
}

function setText(id, t) { const el = document.getElementById(id); if (el) el.textContent = t; }

// ==================== Trade View ====================
let tradeSide = 'BUY';

function switchTradeSide(side) {
  tradeSide = side === 'buy' ? 'BUY' : 'SELL';
  document.querySelectorAll('.side-tab').forEach(t => t.classList.toggle('active', (side === 'buy' && t.classList.contains('buy')) || (side === 'sell' && t.classList.contains('sell'))));
  const btn = document.getElementById('tSubmitBtn');
  btn.textContent = tradeSide === 'BUY' ? '买入' : '卖出';
  btn.className = 'trade-submit ' + (tradeSide === 'BUY' ? 'buy' : 'sell');
}

function switchTradeTab(tab) {
  document.querySelectorAll('.tt').forEach(t => t.classList.toggle('active', t.dataset.tab === tab));
  document.querySelectorAll('.trade-tab-content').forEach(c => c.classList.toggle('active', c.id === 'ttc-' + tab));
}

async function onTradeCodeInput(code) {
  if (code.length < 6) return;
  const s = watchlistData.find(x => x.code === code);
  if (s) {
    document.getElementById('tName').textContent = s.name;
    document.getElementById('tPrice').value = s.price.toFixed(2);
    updTradeAmount();
  } else {
    const d = await api(`/api/kline/${code}?n=1`);
    if (d) { document.getElementById('tName').textContent = d.name; document.getElementById('tPrice').value = d.price.toFixed(2); updTradeAmount(); }
  }
}

function updTradeAmount() {
  const p = parseFloat(document.getElementById('tPrice').value) || 0;
  const q = parseInt(document.getElementById('tQty').value) || 0;
  document.getElementById('tAmount').textContent = '¥' + (p * q).toLocaleString('zh-CN');
}
document.getElementById('tPrice')?.addEventListener('input', updTradeAmount);
document.getElementById('tQty')?.addEventListener('input', updTradeAmount);

function setQuickPct(pct) {
  const p = parseFloat(document.getElementById('tPrice').value) || 0;
  if (p <= 0) return;
  const d = api('/api/account');
  d.then(acc => {
    if (!acc) return;
    const cash = tradeSide === 'BUY' ? acc.available_cash : 0;
    const maxQty = Math.floor(cash / p / 100) * 100;
    document.getElementById('tQty').value = Math.max(100, Math.floor(maxQty * pct / 100) * 100);
    updTradeAmount();
  });
}

async function submitTradeOrder() {
  const code = document.getElementById('tCode').value.trim();
  const price = parseFloat(document.getElementById('tPrice').value);
  const qty = parseInt(document.getElementById('tQty').value);
  if (!code) return toast('请输入代码', 'error');
  if (!price || !qty) return toast('请输入价格和数量', 'error');
  const s = watchlistData.find(x => x.code === code);
  const r = await api('/api/order', { method: 'POST', body: { code, name: s ? s.name : code, side: tradeSide, price, quantity: qty } });
  if (r && r.ok) { toast(r.msg, 'success'); loadTradeData(); }
  else toast(r ? r.msg : '下单失败', 'error');
}

async function loadTradeData() {
  await Promise.all([loadPositions(), loadOrders(), loadFills()]);
}

// ==================== Tick Tabs ====================
function switchTickTab(tab) {
  document.querySelectorAll('.tick-tab').forEach(t => t.classList.toggle('active', t.dataset.tab === tab));
  document.querySelectorAll('.tick-panel').forEach(p => p.classList.toggle('active', p.id === 'tp-' + tab));
}

// ==================== Strategy ====================
let currentStrategy = 'dual_ma';

async function loadStrategies() {
  const d = await api('/api/strategies');
  if (!d) return;
  const list = document.getElementById('strategyList');
  if (!list) return;
  list.innerHTML = Object.entries(d).map(([k, s]) => {
    const icons = { dual_ma: 'MA', rsi_macd: 'RS', etf_rotation: 'RT' };
    return `<div class="strat-item${k === currentStrategy ? ' active' : ''}" onclick="selectStrategy('${k}')">
      <div class="strat-icon">${icons[k] || '??'}</div>
      <div class="strat-meta"><div class="sn">${s.name}</div><div class="ss ${s.status === 'running' ? 'on' : 'off'}">${s.status === 'running' ? '运行中' : '已停止'}</div></div>
    </div>`;
  }).join('');
  loadStrategyCode();
  loadStratParams();
}

async function selectStrategy(k) { currentStrategy = k; loadStrategies(); }

async function loadStrategyCode() {
  const d = await api(`/api/strategy/code/${currentStrategy}`);
  if (!d) return;
  document.getElementById('editorTitle').textContent = d.name;
  document.getElementById('codeEditor').value = d.code;
  updateLineNumbers();
}

function updateLineNumbers() {
  const code = document.getElementById('codeEditor').value;
  document.getElementById('lineNumbers').textContent = Array.from({ length: code.split('\n').length }, (_, i) => i + 1).join('\n');
}
document.getElementById('codeEditor')?.addEventListener('input', updateLineNumbers);
document.getElementById('codeEditor')?.addEventListener('scroll', function () { document.getElementById('lineNumbers').scrollTop = this.scrollTop; });

async function saveStrategy() {
  const code = document.getElementById('codeEditor').value;
  const r = await api(`/api/strategy/code/${currentStrategy}`, { method: 'POST', body: { code } });
  if (r && r.ok) toast('策略已保存', 'success');
}

async function runStrategy() {
  const r = await api('/api/strategy/start', { method: 'POST', body: { strategy: currentStrategy } });
  if (r && r.ok) { toast(r.msg, 'success'); loadStrategies(); }
}

async function stopStrategy() {
  const r = await api('/api/strategy/stop', { method: 'POST', body: { strategy: currentStrategy } });
  if (r && r.ok) { toast(r.msg, 'success'); loadStrategies(); }
}

function backtestStrategy() { switchView('backtest'); }

async function loadStratParams() {
  const d = await api('/api/strategies');
  if (!d || !d[currentStrategy]) return;
  const p = d[currentStrategy].params;
  const el = document.getElementById('stratParams');
  if (!el) return;
  el.innerHTML = Object.entries(p).map(([k, v]) => {
    if (Array.isArray(v)) return '';
    return `<div class="sp-group"><label>${k}</label><input type="number" value="${v}" step="any" data-key="${k}"></div>`;
  }).join('');

  const info = document.getElementById('stratRunInfo');
  if (info) {
    info.innerHTML = `<div style="margin-bottom:6px;font-weight:600;color:var(--text-2)">运行信息</div>
      <div>状态: <span style="color:${d[currentStrategy].status === 'running' ? 'var(--accent)' : 'var(--text-4)'}">${d[currentStrategy].status === 'running' ? '运行中' : '已停止'}</span></div>
      <div>周期: 日线</div>
      <div>基准: 沪深300</div>`;
  }
}

// ==================== Backtest ====================
const BT_PARAMS = {
  dual_ma: [{ key: 'fast_period', label: 'Fast MA', default: 5 }, { key: 'slow_period', label: 'Slow MA', default: 20 }],
  rsi_macd: [{ key: 'rsi_period', label: 'RSI', default: 14 }, { key: 'overbought', label: '超买', default: 70 }, { key: 'oversold', label: '超卖', default: 30 }],
  etf_rotation: [{ key: 'lookback_days', label: '回看', default: 20 }, { key: 'top_n', label: 'Top N', default: 3 }]
};

function updateBtParams() {
  const s = document.getElementById('btStrategy').value;
  const params = BT_PARAMS[s] || [];
  document.getElementById('btParams').innerHTML = params.map(p =>
    `<div class="bt-f"><label>${p.label}</label><input type="number" id="btp_${p.key}" value="${p.default}" step="1"></div>`
  ).join('');
}

async function startBacktest() {
  const strategy = document.getElementById('btStrategy').value;
  const symbols = document.getElementById('btSymbols').value.split(',').map(s => s.trim()).filter(Boolean);
  const freq = document.getElementById('btFreq').value;
  const capital = parseInt(document.getElementById('btCapital').value) || 1000000;
  const start = document.getElementById('btStart').value.replace(/-/g, '');
  const end = document.getElementById('btEnd').value.replace(/-/g, '');
  const params = {};
  (BT_PARAMS[strategy] || []).forEach(p => { const el = document.getElementById(`btp_${p.key}`); if (el) params[p.key] = parseFloat(el.value) || p.default; });

  document.getElementById('btProgress').classList.remove('hidden');
  document.getElementById('btMetrics').innerHTML = '';
  document.getElementById('btCharts').innerHTML = '';

  const r = await api('/api/backtest', { method: 'POST', body: { strategy, symbols, freq, start_date: start, end_date: end, capital, params } });
  if (!r || r.error) { document.getElementById('btProgText').textContent = 'Error: ' + (r?.error || '请求失败'); return; }
  pollBtTask(r.task_id);
}

async function pollBtTask(id) {
  const d = await api(`/api/task/${id}`);
  if (!d) return;
  const fill = document.getElementById('btProgFill');
  const text = document.getElementById('btProgText');
  if (fill) fill.style.width = d.progress + '%';
  if (text) text.textContent = d.message;
  if (d.status === 'running') setTimeout(() => pollBtTask(id), 400);
  else if (d.status === 'done') showBtResults(id);
  else { if (text) text.textContent = 'Error: ' + (d.error || '未知错误'); }
}

async function showBtResults(id) {
  const d = await api(`/api/report/${id}`);
  if (!d) return;
  const m = d.metrics || {};
  document.getElementById('btMetrics').innerHTML = [
    { l: '收益率', v: `${m.total_return >= 0 ? '+' : ''}${(m.total_return || 0).toFixed(2)}%`, c: m.total_return >= 0 ? 'profit' : 'loss' },
    { l: '夏普', v: (m.sharpe_ratio || 0).toFixed(2), c: '' },
    { l: '最大回撤', v: `${(m.max_drawdown || 0).toFixed(2)}%`, c: 'loss' },
    { l: '胜率', v: `${(m.win_rate || 0).toFixed(1)}%`, c: '' },
    { l: '交易次数', v: m.total_trades || 0, c: '' },
    { l: '耗时', v: `${(d.elapsed || 0).toFixed(2)}s`, c: '' },
  ].map(i => `<div class="bt-m"><div class="label">${i.l}</div><div class="value ${i.c}">${i.v}</div></div>`).join('');

  let charts = Object.values(d.images || {}).map(url => `<img src="${url}" loading="lazy">`).join('');
  if (d.trades && d.trades.length) {
    charts += `<div class="trade-log"><div class="panel-header"><span class="mdi-title">交易记录</span></div>
      <table class="dt"><thead><tr><th>时间</th><th>代码</th><th>方向</th><th>价格</th><th>数量</th><th>盈亏</th></tr></thead>
      <tbody>${d.trades.map(t => {
        const cls = (t.pnl || 0) >= 0 ? 'profit' : 'loss';
        const sc = t.side === 'BUY' ? 'buy' : 'sell';
        return `<tr><td>${t.time || '-'}</td><td>${t.symbol || '-'}</td><td><span class="tag ${sc}">${t.side === 'BUY' ? '买' : '卖'}</span></td>
          <td>${(t.price || 0).toFixed(2)}</td><td>${t.quantity || 0}</td><td class="${cls}">${t.pnl != null ? (t.pnl >= 0 ? '+' : '') + t.pnl.toFixed(0) : '-'}</td></tr>`;
      }).join('')}</tbody></table></div>`;
  }
  document.getElementById('btCharts').innerHTML = charts;
  document.getElementById('btProgress').classList.add('hidden');
}

async function loadTaskList() {
  const d = await api('/api/tasks');
  if (!d) return;
  const el = document.getElementById('btTasks');
  if (!el) return;
  const entries = Object.entries(d).slice(-5).reverse();
  if (!entries.length) { el.innerHTML = '<div style="font-size:10px;color:var(--text-4);padding:6px;">暂无历史任务</div>'; return; }
  el.innerHTML = entries.map(([id, t]) => {
    const dot = t.status === 'running' ? 'running' : t.status === 'done' ? 'done' : 'error';
    return `<div class="bt-task" onclick="showBtResults('${id}')">
      <span class="bt-dot ${dot}"></span><span>${t.config?.strategy || '?'}</span><span style="margin-left:auto;color:var(--text-4)">${t.progress}%</span>
    </div>`;
  }).join('');
}

// ==================== Risk ====================
async function loadRiskData() {
  const d = await api('/api/risk/monitor');
  if (!d) return;
  setText('rcTodayPnl', (d.today_pnl >= 0 ? '+' : '') + '¥' + Math.abs(d.today_pnl));
  setText('rcTrades', d.today_trades);
  setText('rcDrawdown', d.current_drawdown + '%');
  setText('rcBreaker', d.circuit_breaker);

  // 仓位分布
  const el = document.getElementById('rcPositionChart');
  if (el && d.position_distribution) {
    el.innerHTML = d.position_distribution.map(p => {
      const color = p.code === 'CASH' ? 'var(--text-4)' : 'var(--accent)';
      return `<div style="display:flex;align-items:center;gap:6px;padding:3px 0;font-size:11px;">
        <div style="width:8px;height:8px;border-radius:2px;background:${color};flex-shrink:0;"></div>
        <span style="flex:1;color:var(--text-2)">${p.name}</span>
        <span class="text-mono" style="width:50px;text-align:right;">${p.pct}%</span>
        <span class="text-mono" style="width:80px;text-align:right;color:var(--text-3)">¥${p.value.toLocaleString()}</span>
      </div>`;
    }).join('');
  }

  // 止损监控
  const tbody = document.querySelector('#riskTable tbody');
  if (tbody) {
    if (!d.stop_monitor.length) { tbody.innerHTML = '<tr><td colspan="8" class="empty-row">暂无持仓</td></tr>'; return; }
    tbody.innerHTML = d.stop_monitor.map(r => {
      const cls = r.pnl_pct >= 0 ? 'profit' : 'loss';
      const stCls = r.status === '正常' ? '' : r.status === '预警' ? 'loss' : 'loss';
      return `<tr>
        <td>${r.code}</td><td>${r.name}</td><td>${r.cost.toFixed(2)}</td><td>${r.current.toFixed(2)}</td>
        <td class="${cls}">${r.pnl_pct >= 0 ? '+' : ''}${r.pnl_pct.toFixed(2)}%</td>
        <td>${r.stop_price}</td><td class="${stCls}">${r.status}</td>
        <td>${r.status !== '正常' ? `<button class="tag sell" onclick="quickSell('${r.code}','${r.name}',0,${r.current})">卖出</button>` : ''}</td>
      </tr>`;
    }).join('');
  }
}

async function saveRiskConfig() {
  const cfg = {
    max_single_position_pct: parseInt(document.getElementById('rcSingle').value),
    max_total_position_pct: parseInt(document.getElementById('rcTotal').value),
    min_cash_pct: parseInt(document.getElementById('rcCash').value),
    daily_stop_loss_pct: parseFloat(document.getElementById('rcDailyStop').value),
    max_drawdown_pct: parseInt(document.getElementById('rcMaxDD').value),
  };
  const r = await api('/api/risk/config', { method: 'POST', body: cfg });
  if (r && r.ok) toast('风控配置已保存', 'success');
}

// ==================== Init ====================
loadWatchlist().then(() => { loadKline(); renderOrderbook(); });
