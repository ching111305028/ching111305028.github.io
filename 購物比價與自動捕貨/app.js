const DEDUP_COOLDOWN_MS = 24 * 60 * 60 * 1000; // 24 小時防重複冷卻

const state = {
  notifyCount: 0,
  lastNotifiedPrice: null,
  lastNotifiedAt: null,
  pendingList: null,
  orders: [],
  orderSeq: 0,
};

function $(id) {
  return document.getElementById(id);
}

function getConfigFromInputs() {
  return {
    specKey: $("specKey").value.trim(),
    displayName: $("displayName").value.trim(),
    platform: $("platform").value.trim(),
    currentStock: Number($("currentStock").value),
    reorderThreshold: Number($("reorderThreshold").value),
    baselineUnitPrice: Number($("baselineUnitPrice").value),
    fetchedAt: $("fetchedAt").value.trim(),
    itemPrice: Number($("itemPrice").value),
    unitCount: Math.max(1, Number($("unitCount").value)),
    freeShippingThreshold: Number($("freeShippingThreshold").value),
    baseShippingFee: Number($("baseShippingFee").value),
    isFreeShippingItem: $("isFreeShippingItem").checked,
  };
}

function calcEffectiveShipping(cfg) {
  if (cfg.isFreeShippingItem) return 0;
  if (cfg.itemPrice >= cfg.freeShippingThreshold) return 0;
  return cfg.baseShippingFee;
}

function calcLandedUnitPrice(cfg) {
  const shipping = calcEffectiveShipping(cfg);
  return Number(((cfg.itemPrice + shipping) / cfg.unitCount).toFixed(2));
}

function evaluateSnapshot() {
  const cfg = getConfigFromInputs();
  const shippingFee = calcEffectiveShipping(cfg);
  const landedUnitPrice = calcLandedUnitPrice(cfg);
  const fetchedTimeMs = Date.parse(cfg.fetchedAt) || Date.now();

  const isPriceDrop = landedUnitPrice < cfg.baselineUnitPrice;
  const isSamePriceInCooldown =
    state.lastNotifiedPrice !== null &&
    state.lastNotifiedPrice === landedUnitPrice &&
    state.lastNotifiedAt !== null &&
    fetchedTimeMs - Date.parse(state.lastNotifiedAt) < DEDUP_COOLDOWN_MS;

  const isStockLow = cfg.currentStock <= cfg.reorderThreshold;

  let message = `含運單價：NT$ ${landedUnitPrice.toFixed(2)}（商品 ${cfg.itemPrice} + 運費 ${shippingFee}，共 ${cfg.unitCount} 份），基準單價：NT$ ${cfg.baselineUnitPrice.toFixed(2)}。`;

  if (!isPriceDrop) {
    message += " 結果：未低於基準單價，不觸發提醒。";
    renderStatus(message);
    return;
  }

  if (isSamePriceInCooldown) {
    message += " 結果：同一價格在 24 小時冷卻期內，已抑制重複通知（通知次數不增加）。";
    renderStatus(message);
    return;
  }

  // 觸發有效降價通知
  state.notifyCount += 1;
  state.lastNotifiedPrice = landedUnitPrice;
  state.lastNotifiedAt = cfg.fetchedAt;

  if (!isStockLow) {
    message += ` 結果：已發送第 ${state.notifyCount} 次降價通知，但目前庫存（${cfg.currentStock}）高於補貨門檻（${cfg.reorderThreshold}），不產生補貨清單。`;
    renderStatus(message);
    return;
  }

  // 降價且存量不足 -> 產生待確認補貨清單
  const deficit = Math.max(1, cfg.reorderThreshold + 1 - cfg.currentStock);
  const suggestedPacks = Math.max(1, Math.ceil(deficit / cfg.unitCount));

  state.pendingList = {
    listId: `LST-${Date.now().toString().slice(-6)}`,
    createdAt: cfg.fetchedAt,
    status: "PENDING_CONFIRMATION",
    item: {
      specKey: cfg.specKey,
      displayName: cfg.displayName,
      platform: cfg.platform,
      currentStock: cfg.currentStock,
      reorderThreshold: cfg.reorderThreshold,
      baselineUnitPrice: cfg.baselineUnitPrice,
      packPrice: cfg.itemPrice,
      unitsPerPack: cfg.unitCount,
      shippingFee,
      landedUnitPrice,
      suggestedPacks,
      selected: true,
    },
  };

  message += ` 結果：符合降價且存量不足（${cfg.currentStock} <= ${cfg.reorderThreshold}），已發送第 ${state.notifyCount} 次通知並建立待確認補貨清單！`;
  renderStatus(message);
  renderPendingList();
}

function confirmSimulatedOrder() {
  if (!state.pendingList || state.pendingList.status !== "PENDING_CONFIRMATION") {
    return;
  }

  const selectedCheckbox = $("pendingSelected");
  const packsInput = $("pendingPacks");
  const isSelected = selectedCheckbox ? selectedCheckbox.checked : true;
  const packs = Math.max(1, Number(packsInput ? packsInput.value : 1));

  state.pendingList.status = "CONFIRMED";

  if (!isSelected) {
    renderPendingList();
    renderStatus("此待確認清單已取消勾選略過，未產生模擬訂單。");
    return;
  }

  const line = state.pendingList.item;
  const totalUnitsAdded = line.unitsPerPack * packs;
  const subtotal = Number((line.packPrice * packs).toFixed(2));
  const totalAmount = Number((subtotal + line.shippingFee).toFixed(2));
  const projectedStock = line.currentStock + totalUnitsAdded;

  state.orderSeq += 1;
  const order = {
    orderId: `SIM-20261205-${String(state.orderSeq).padStart(3, "0")}`,
    sourceListId: state.pendingList.listId,
    platform: line.platform,
    displayName: line.displayName,
    packsOrdered: packs,
    totalUnitsAdded,
    landedUnitPrice: line.landedUnitPrice,
    totalAmount,
    projectedStock,
  };

  state.orders.unshift(order);

  // 更新輸入框中的現有庫存與基準單價，方便接續測試
  $("currentStock").value = projectedStock;
  $("baselineUnitPrice").value = line.landedUnitPrice;

  renderPendingList();
  renderOrders();
  renderStatus(`已確認並產生模擬訂單 ${order.orderId}（金額 NT$ ${order.totalAmount}，預估補後庫存 ${order.projectedStock} 包）。`);
}

function renderStatus(msg) {
  $("statusBox").textContent = msg;
  $("notifyCount").textContent = state.notifyCount;
  $("lastNotifiedPrice").textContent =
    state.lastNotifiedPrice !== null ? `NT$ ${state.lastNotifiedPrice.toFixed(2)}` : "-";
  $("lastNotifiedAt").textContent = state.lastNotifiedAt || "-";
}

function renderPendingList() {
  const box = $("pendingListBox");
  if (!state.pendingList || state.pendingList.status !== "PENDING_CONFIRMATION") {
    box.innerHTML = "目前沒有待確認補貨清單。";
    return;
  }

  const line = state.pendingList.item;
  box.innerHTML = `
    <div class="pending-item">
      <div><strong>清單編號：</strong>${state.pendingList.listId}（建立時間：${state.pendingList.createdAt}）</div>
      <div><strong>商品：</strong>[${line.platform}] ${line.displayName}（每組 ${line.unitsPerPack} 包，每組 NT$ ${line.packPrice}）</div>
      <div><strong>含運單價：</strong>NT$ ${line.landedUnitPrice.toFixed(2)} / 包（基準 NT$ ${line.baselineUnitPrice.toFixed(2)} / 包）</div>
      <div><strong>庫存狀態：</strong>現有 ${line.currentStock} 包 / 門檻 ${line.reorderThreshold} 包</div>
      <div class="pending-controls">
        <label class="checkbox-row" style="margin:0;">
          <input id="pendingSelected" type="checkbox" checked /> 保留此品項
        </label>
        <label style="flex-direction:row;align-items:center;margin:0;">
          訂購組數：
          <input id="pendingPacks" type="number" min="1" value="${line.suggestedPacks}" />
        </label>
        <button id="btn-confirm-order" type="button" class="primary" style="width:auto;margin:0;">
          確認產生模擬訂單
        </button>
      </div>
    </div>
  `;

  $("btn-confirm-order").addEventListener("click", confirmSimulatedOrder);
}

function renderOrders() {
  const box = $("ordersBox");
  if (state.orders.length === 0) {
    box.innerHTML = "尚無模擬訂單。";
    return;
  }

  box.innerHTML = state.orders
    .map(
      (o) => `
      <div class="order-item">
        <div><strong>模擬單號：</strong>${o.orderId}（來源清單：${o.sourceListId}）</div>
        <div><strong>品項：</strong>[${o.platform}] ${o.displayName} × ${o.packsOrdered} 組（+${o.totalUnitsAdded} 包）</div>
        <div><strong>含運單價：</strong>NT$ ${o.landedUnitPrice.toFixed(2)} / 包｜<strong>模擬總金額：</strong>NT$ ${o.totalAmount}</div>
        <div><strong>補後庫存：</strong>${o.projectedStock} 包</div>
      </div>
    `
    )
    .join("");
}

function applyPreset(preset) {
  if (preset === "small") {
    $("fetchedAt").value = "2026-12-05T10:00:00";
    $("itemPrice").value = 120;
    $("unitCount").value = 1;
    $("freeShippingThreshold").value = 599;
    $("baseShippingFee").value = 80;
    $("isFreeShippingItem").checked = false;
  } else if (preset === "large") {
    $("fetchedAt").value = "2026-12-05T10:00:00";
    $("itemPrice").value = 312;
    $("unitCount").value = 24;
    $("freeShippingThreshold").value = 599;
    $("baseShippingFee").value = 80;
    $("isFreeShippingItem").checked = true;
  } else if (preset === "dup") {
    $("fetchedAt").value = "2026-12-05T10:30:00";
    $("itemPrice").value = 312;
    $("unitCount").value = 24;
    $("freeShippingThreshold").value = 599;
    $("baseShippingFee").value = 80;
    $("isFreeShippingItem").checked = true;
  }
  evaluateSnapshot();
}

function resetAll() {
  state.notifyCount = 0;
  state.lastNotifiedPrice = null;
  state.lastNotifiedAt = null;
  state.pendingList = null;
  state.orders = [];
  state.orderSeq = 0;

  $("currentStock").value = 2;
  $("reorderThreshold").value = 3;
  $("baselineUnitPrice").value = 15;
  applyPreset("large");
  renderOrders();
}

$("btn-evaluate").addEventListener("click", evaluateSnapshot);
$("btn-case-a-small").addEventListener("click", () => applyPreset("small"));
$("btn-case-a-large").addEventListener("click", () => applyPreset("large"));
$("btn-case-b-dup").addEventListener("click", () => applyPreset("dup"));
$("btn-reset").addEventListener("click", resetAll);

renderOrders();