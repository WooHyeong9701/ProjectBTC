const won = new Intl.NumberFormat("ko-KR", {
  style: "currency",
  currency: "KRW",
  maximumFractionDigits: 0,
});

const $ = (id) => document.getElementById(id);
let currentHistoryTab = "orders";
let historyCache = {
  orders: [],
  decisions: [],
  events: [],
  equity: [],
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || response.statusText);
  }
  return response.json();
}

function signedWon(value) {
  const amount = Number(value || 0);
  const text = won.format(amount);
  if (amount > 0) return `+${text}`;
  return text;
}

function fmtTime(value) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("ko-KR", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function sideLabel(side) {
  return side === "bid" ? "매수" : "매도";
}

function actionLabel(action) {
  const labels = {
    buy: "매수",
    sell: "매도",
    hold: "관망",
  };
  return labels[action] || action || "-";
}

function statusLabel(status) {
  const labels = {
    done: "체결 완료",
    wait: "대기",
    cancel: "취소",
    partial_filled_cancelled: "부분 체결",
    simulated_filled: "모의 체결",
    dry_run_signal: "신호 기록",
    unknown: "확인 필요",
  };
  return labels[status] || status || "-";
}

function statusClass(status) {
  if (status === "done" || status === "partial_filled_cancelled" || status === "simulated_filled") {
    return "ok";
  }
  if (status === "wait") return "wait";
  if (status === "cancel") return "cancel";
  return "";
}

function fmtVolume(value) {
  const amount = Number(value || 0);
  if (!amount) return "-";
  return new Intl.NumberFormat("ko-KR", {
    maximumFractionDigits: amount < 1 ? 8 : 4,
  }).format(amount);
}

function renderStatus(status) {
  $("botState").textContent = status.enabled ? "실행 중" : "정지";
  $("invested").textContent = won.format(status.safety?.invested_krw || 0);
  $("pnl").textContent = signedWon(status.safety?.bot_pnl_krw || 0);
  $("pnl").className = Number(status.safety?.bot_pnl_krw || 0) >= 0 ? "positive" : "negative";
  $("nextRun").textContent = fmtTime(status.next_run_at_kst);
  $("tradeTime").textContent = `${status.candle_unit || "-"} · ${status.run_interval_minutes || "-"}분`;

  const badge = $("modeBadge");
  badge.textContent = status.live_trading ? "LIVE" : "SAFE";
  badge.className = `badge ${status.live_trading ? "live" : "safe"}`;

  const positions = Object.fromEntries((status.positions || []).map((item) => [item.market, item]));
  $("markets").innerHTML = (status.markets || [])
    .map((market) => {
      const position = positions[market];
      const price = status.prices?.[market];
      const invested = Number(position?.invested_krw || 0);
      return `
        <article class="market">
          <div>
            <div class="market-name">${market}</div>
            <div class="market-price">${price ? won.format(price) : "-"} · 투입 ${won.format(invested)}</div>
          </div>
          <span class="pill">${position && Number(position.volume) > 0 ? "보유" : "대기"}</span>
        </article>
      `;
    })
    .join("");
}

function renderDecisions(items) {
  $("decisions").innerHTML =
    items
      .slice(0, 8)
      .map((item) => {
        const action = item.action || "hold";
        return `
          <article class="item compact-card">
            <div class="card-head">
              <div>
                <div class="item-title">${item.market}</div>
                <div class="item-meta">${item.reason}</div>
              </div>
              <span class="pill ${action}">${actionLabel(action)}</span>
            </div>
            <div class="item-meta">${fmtTime(item.ts)}</div>
          </article>
        `;
      })
      .join("") || `<article class="item"><div class="item-meta">기록 없음</div></article>`;
}

function renderOrders(items) {
  $("orders").innerHTML =
    items
      .slice(0, 8)
      .map((item) => {
        const pnl = item.realized_pnl_krw;
        const detail = pnl == null ? statusLabel(item.status) : `${statusLabel(item.status)} · 손익 ${signedWon(pnl)}`;
        return `
          <article class="item compact-card">
            <div class="card-head">
              <div>
                <div class="item-title">${item.market}</div>
                <div class="item-meta">${sideLabel(item.side)} · ${won.format(item.requested_krw || item.gross_krw || 0)}</div>
              </div>
              <span class="pill ${statusClass(item.status)}">${statusLabel(item.status)}</span>
            </div>
            <div class="item-meta">${detail} · ${fmtTime(item.ts)}</div>
          </article>
        `;
      })
      .join("") || `<article class="item"><div class="item-meta">기록 없음</div></article>`;
}

function renderHistory() {
  const items = historyCache[currentHistoryTab] || [];
  $("history").innerHTML =
    items
      .map((item) => {
        if (currentHistoryTab === "orders") {
          const pnl = item.realized_pnl_krw == null ? "" : ` · 손익 ${signedWon(item.realized_pnl_krw)}`;
          const amount = item.requested_krw || item.gross_krw || 0;
          return `
            <article class="item history-card">
              <div class="card-head">
                <div>
                  <div class="item-title">${item.market}</div>
                  <div class="item-meta">${sideLabel(item.side)} · ${fmtTime(item.ts)}</div>
                </div>
                <span class="pill ${statusClass(item.status)}">${statusLabel(item.status)}</span>
              </div>
              <div class="metric-grid">
                <div class="metric"><span>주문</span><strong>${won.format(amount)}</strong></div>
                <div class="metric"><span>체결</span><strong>${fmtVolume(item.executed_volume)}</strong></div>
                <div class="metric"><span>수수료</span><strong>${won.format(item.paid_fee || 0)}</strong></div>
                <div class="metric"><span>손익</span><strong>${item.realized_pnl_krw == null ? "-" : signedWon(item.realized_pnl_krw)}</strong></div>
              </div>
            </article>
          `;
        }
        if (currentHistoryTab === "decisions") {
          const action = item.action || "hold";
          return `
            <article class="item history-card">
              <div class="card-head">
                <div>
                  <div class="item-title">${item.market}</div>
                  <div class="item-meta">${won.format(item.price || 0)} · ${fmtTime(item.ts)}</div>
                </div>
                <span class="pill ${action}">${actionLabel(action)}</span>
              </div>
              <div class="item-meta">${item.reason} · ${won.format(item.price || 0)} · ${fmtTime(item.ts)}</div>
            </article>
          `;
        }
        if (currentHistoryTab === "events") {
          return `
            <article class="item">
              <div class="item-title">${item.type} <span class="pill">${item.level}</span></div>
              <div class="item-meta">${item.message} · ${fmtTime(item.ts)}</div>
            </article>
          `;
        }
        return `
          <article class="item">
            <div class="item-title">${signedWon(item.realized_pnl_krw + item.unrealized_pnl_krw)}</div>
            <div class="item-meta">투입 ${won.format(item.invested_krw || 0)} · 평가손익 ${signedWon(item.unrealized_pnl_krw || 0)} · ${fmtTime(item.ts)}</div>
          </article>
        `;
      })
      .join("") || `<article class="item"><div class="item-meta">기록 없음</div></article>`;
}

async function loadHistory() {
  const [orders, decisions, events, equity] = await Promise.all([
    api("/api/orders?limit=1000"),
    api("/api/decisions?limit=3000"),
    api("/api/events?limit=1000"),
    api("/api/equity?limit=1000"),
  ]);
  historyCache = { orders, decisions, events, equity };
  renderHistory();
}

async function refresh() {
  const [status, decisions, orders] = await Promise.all([
    api("/api/status"),
    api("/api/decisions?limit=20"),
    api("/api/orders?limit=20"),
  ]);
  renderStatus(status);
  renderDecisions(decisions);
  renderOrders(orders);
}

async function refreshAll() {
  const button = $("refreshAllBtn");
  button.disabled = true;
  button.classList.add("loading");
  document.body.style.cursor = "progress";
  try {
    await Promise.all([refresh(), loadHistory()]);
  } finally {
    document.body.style.cursor = "";
    button.classList.remove("loading");
    button.disabled = false;
  }
}

async function action(path) {
  document.body.style.cursor = "progress";
  try {
    await api(path, { method: "POST" });
    await refreshAll();
  } finally {
    document.body.style.cursor = "";
  }
}

$("startBtn").addEventListener("click", () => action("/api/bot/start"));
$("stopBtn").addEventListener("click", () => action("/api/bot/stop"));
$("runBtn").addEventListener("click", () => action("/api/bot/run-once"));
$("telegramBtn").addEventListener("click", () => action("/api/telegram/test"));
$("refreshBtn").addEventListener("click", refresh);
$("refreshAllBtn").addEventListener("click", refreshAll);
$("loadHistoryBtn").addEventListener("click", loadHistory);
document.querySelectorAll("[data-history-tab]").forEach((button) => {
  button.addEventListener("click", () => {
    currentHistoryTab = button.dataset.historyTab;
    document.querySelectorAll("[data-history-tab]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    renderHistory();
  });
});

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

refresh().catch((error) => {
  $("botState").textContent = "오류";
  $("decisions").innerHTML = `<article class="item"><div class="item-meta">${error.message}</div></article>`;
});
loadHistory().catch(() => {});

setInterval(() => {
  refresh().catch(() => {});
}, 30000);
