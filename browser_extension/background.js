// YoinkDL v11.2 — Фоновий Service Worker (Manifest V3)
// Утримує Native Messaging порт під час завантаження, підтримує кеш-режим, розпізнає активне відео стрічки TikTok і відправку в Telegram.

importScripts("tiktok_detector.js");

const HOST_NAME = "com.yoinkdl.host";

let nativePort = null;
let reqCounter = 0;
let activeDownloadReqId = null;
let activeAutoTelegram = false;
let idleDisconnectTimer = null;
const pendingCallbacks = new Map();

let dlState = {
  status: "idle", // idle | downloading | done | error | cancelled
  percent: 0,
  speed: "",
  eta: "",
  statusText: "Готово до роботи",
  url: "",
  format: "video",
  filepath: "",
  filename: "",
  title: "",
  in_cache: false,
  copied_to_clipboard: false,
  error: ""
};

async function persistState() {
  try {
    if (chrome.storage && chrome.storage.session) {
      await chrome.storage.session.set({ yoinkState: dlState });
    } else {
      await chrome.storage.local.set({ yoinkState: dlState });
    }
  } catch (_) {}
  try {
    chrome.runtime.sendMessage({ type: "YOINK_STATE", state: dlState }).catch(() => {});
  } catch (_) {}
}

function resetIdleStateObject() {
  dlState = {
    status: "idle",
    percent: 0,
    speed: "",
    eta: "",
    statusText: "Готово до роботи",
    url: "",
    format: dlState.format || "video",
    filepath: "",
    filename: "",
    title: "",
    in_cache: false,
    copied_to_clipboard: false,
    error: ""
  };
}

async function restorePersistedState() {
  try {
    const store = (chrome.storage && chrome.storage.session) ? chrome.storage.session : chrome.storage.local;
    const data = await store.get("yoinkState");
    if (data && data.yoinkState) {
      dlState = { ...dlState, ...data.yoinkState };
      if (dlState.status === "downloading" && !nativePort) {
        resetIdleStateObject();
      }
    }
  } catch (_) {}
}

restorePersistedState();

function updateBadge(text, color) {
  try {
    chrome.action.setBadgeText({ text: text || "" });
    if (text && color) {
      chrome.action.setBadgeBackgroundColor({ color });
    }
  } catch (_) {}
}

function scheduleIdlePortDisconnect(delayMs = 500) {
  if (idleDisconnectTimer) {
    clearTimeout(idleDisconnectTimer);
    idleDisconnectTimer = null;
  }
  idleDisconnectTimer = setTimeout(() => {
    idleDisconnectTimer = null;
    if (!activeDownloadReqId && pendingCallbacks.size === 0 && nativePort) {
      try {
        nativePort.disconnect();
      } catch (_) {}
      nativePort = null;
    }
  }, delayMs);
}

// ----------------------------------------------------------------------
// Автовизначення активного ролика у стрічці рекомендацій TikTok (tiktok.com/)
// ----------------------------------------------------------------------
async function detectTikTokFeedVideoInTab(tabId) {
  if (!tabId || !chrome.scripting || !chrome.scripting.executeScript) {
    return { found: false, url: "" };
  }
  const extractorFn = globalThis.YoinkTikTokDetector.extractActiveTikTokItemFromPage;
  for (const worldMode of ["MAIN", "ISOLATED"]) {
    try {
      const results = await chrome.scripting.executeScript({
        target: { tabId },
        world: worldMode,
        func: extractorFn
      });
      if (results && results[0] && results[0].result && results[0].result.found && results[0].result.url) {
        return results[0].result;
      }
    } catch (_) {}
  }
  return { found: false, url: "" };
}

async function resolveEffectiveTabUrl(tab, rawCandidateUrl = "") {
  const base = String(rawCandidateUrl || (tab && tab.url) || "").trim();
  const isFeed = globalThis.YoinkTikTokDetector.isGenericTikTokFeedUrl(base);
  if (isFeed && tab && tab.id) {
    const detected = await detectTikTokFeedVideoInTab(tab.id);
    if (detected && detected.found && detected.url) {
      return { url: detected.url, tiktokResolved: true, source: detected.source || "dom" };
    }
  }
  return { url: base, tiktokResolved: false, source: "tab" };
}

// ----------------------------------------------------------------------
// Підключення до Native Messaging Host (yoinkdl_host.exe)
// ----------------------------------------------------------------------
function ensureNativePort() {
  if (idleDisconnectTimer) {
    clearTimeout(idleDisconnectTimer);
    idleDisconnectTimer = null;
  }
  if (nativePort) {
    return nativePort;
  }

  nativePort = chrome.runtime.connectNative(HOST_NAME);

  nativePort.onMessage.addListener((msg) => {
    if (!msg || typeof msg !== "object") return;

    if (msg.type === "progress") {
      if (activeDownloadReqId && msg.id === activeDownloadReqId) {
        const pct = typeof msg.percent === "number" ? msg.percent : 0;
        dlState.status = "downloading";
        dlState.percent = pct;
        dlState.speed = msg.speed || "";
        dlState.eta = msg.eta || "";
        dlState.statusText = msg.status || "Завантаження...";
        if (msg.title) dlState.title = msg.title;
        updateBadge(`${Math.round(pct)}%`, "#6366F1");
        persistState();
      }
      return;
    }

    if (msg.type === "result") {
      const cb = pendingCallbacks.get(msg.id);
      if (cb) {
        pendingCallbacks.delete(msg.id);
        cb(msg);
      }

      if (msg.cmd === "download_now" && msg.id === activeDownloadReqId) {
        const shouldSendTelegram = activeAutoTelegram;
        activeDownloadReqId = null;
        activeAutoTelegram = false;

        if (msg.ok) {
          dlState.status = "done";
          dlState.percent = 100;
          dlState.speed = "";
          dlState.eta = "";
          dlState.filepath = msg.filepath || "";
          dlState.filename = msg.filename || "";
          dlState.title = msg.title || msg.filename || "";
          dlState.in_cache = Boolean(msg.in_cache);
          dlState.copied_to_clipboard = Boolean(msg.copied_to_clipboard);
          dlState.error = "";
          if (dlState.in_cache) {
            dlState.statusText =
              msg.copied_to_clipboard === false
                ? "У кеші · натисніть «Копіювати» (Ctrl+V)"
                : "У кеші · скопійовано в буфер (Ctrl+V)";
          } else {
            dlState.statusText = msg.message || "Завантажено успішно!";
          }
          updateBadge("✓", "#22C55E");

          if (shouldSendTelegram && dlState.filepath) {
            dlState.statusText = "Копіювання файлу та відкриття Telegram...";
            persistState();
            sendHostCommand("send_to_telegram", { filepath: dlState.filepath }, 7000).then((tgRes) => {
              if (tgRes && tgRes.ok) {
                dlState.statusText = tgRes.message || "Файл скопійовано! Натисніть Ctrl+V у Telegram.";
              } else if (tgRes && tgRes.error) {
                dlState.statusText = `Завантажено, але: ${tgRes.error}`;
              }
              persistState();
              scheduleIdlePortDisconnect(250);
            });
            return;
          }
        } else if (msg.cancelled) {
          dlState.status = "cancelled";
          dlState.percent = 0;
          dlState.speed = "";
          dlState.eta = "";
          dlState.error = "";
          dlState.statusText = "Скасовано. Тимчасові файли видалено.";
          updateBadge("", "#6366F1");
        } else {
          dlState.status = "error";
          dlState.percent = 0;
          dlState.speed = "";
          dlState.eta = "";
          dlState.error = msg.error || "Помилка завантаження";
          dlState.statusText = dlState.error;
          updateBadge("!", "#DC2626");
        }
        persistState();
        scheduleIdlePortDisconnect(250);
      } else if (!activeDownloadReqId && pendingCallbacks.size === 0) {
        scheduleIdlePortDisconnect(350);
      }
    }
  });

  nativePort.onDisconnect.addListener(() => {
    const err = chrome.runtime.lastError ? chrome.runtime.lastError.message : "Native Host відключено";
    nativePort = null;

    for (const [, cb] of pendingCallbacks.entries()) {
      cb({
        ok: false,
        disconnected: true,
        error: mapDisconnectError(err)
      });
    }
    pendingCallbacks.clear();

    if (activeDownloadReqId) {
      activeDownloadReqId = null;
      activeAutoTelegram = false;
      dlState.status = "error";
      dlState.error = mapDisconnectError(err);
      dlState.statusText = dlState.error;
      updateBadge("!", "#DC2626");
      persistState();
    }
  });

  return nativePort;
}

function mapDisconnectError(rawErr) {
  const low = String(rawErr || "").toLowerCase();
  if (low.includes("not found") || low.includes("forbidden") || low.includes("access")) {
    return "Native Host не підключено. Відкрийте YoinkDL → «🧩 Плагін» → «Підключити Native Host».";
  }
  return rawErr || "Зв'язок із YoinkDL перервано.";
}

function sendHostCommand(cmd, payload = {}, timeoutMs = 10000) {
  return new Promise((resolve) => {
    let port;
    try {
      port = ensureNativePort();
    } catch (e) {
      resolve({ ok: false, error: mapDisconnectError(e.message) });
      return;
    }

    const id = String(++reqCounter);
    let timer = null;
    if (timeoutMs > 0) {
      timer = setTimeout(() => {
        if (pendingCallbacks.has(id)) {
          pendingCallbacks.delete(id);
          resolve({ ok: false, error: "Час очікування відповіді від YoinkDL вичерпано." });
        }
      }, timeoutMs);
    }

    pendingCallbacks.set(id, (resp) => {
      if (timer) clearTimeout(timer);
      resolve(resp);
    });

    try {
      port.postMessage({ id, cmd, ...payload });
    } catch (e) {
      if (timer) clearTimeout(timer);
      pendingCallbacks.delete(id);
      resolve({ ok: false, error: mapDisconnectError(e.message) });
    }
  });
}

async function startBackgroundDownload(url, format, autoSendTelegram = false, toCache = false) {
  const cleanUrl = String(url || "").trim();
  const cleanFmt = ["video", "mp3", "m4a"].includes(format) ? format : "video";
  const cacheFlag = Boolean(toCache);
  if (!cleanUrl.startsWith("http://") && !cleanUrl.startsWith("https://")) {
    return { ok: false, error: "Вставте коректне http/https посилання." };
  }

  let port;
  try {
    port = ensureNativePort();
  } catch (e) {
    return { ok: false, error: mapDisconnectError(e.message) };
  }

  const id = String(++reqCounter);
  activeDownloadReqId = id;
  activeAutoTelegram = Boolean(autoSendTelegram);
  dlState = {
    status: "downloading",
    percent: 0,
    speed: "",
    eta: "",
    statusText: autoSendTelegram
      ? "Завантаження для відправки в Telegram..."
      : (cacheFlag ? "Завантаження у кеш..." : "Запуск завантаження у фоні..."),
    url: cleanUrl,
    format: cleanFmt,
    filepath: "",
    filename: "",
    title: "",
    in_cache: false,
    copied_to_clipboard: false,
    error: ""
  };
  updateBadge("0%", "#6366F1");
  await persistState();

  try {
    port.postMessage({
      id,
      cmd: "download_now",
      url: cleanUrl,
      format: cleanFmt,
      to_cache: cacheFlag
    });
    return { ok: true, id, state: dlState };
  } catch (e) {
    activeDownloadReqId = null;
    activeAutoTelegram = false;
    const msg = mapDisconnectError(e.message);
    dlState.status = "error";
    dlState.error = msg;
    dlState.statusText = msg;
    updateBadge("!", "#DC2626");
    await persistState();
    return { ok: false, error: msg };
  }
}

// ----------------------------------------------------------------------
// Контекстне меню браузера (із автовизначенням відео у стрічці TikTok)
// ----------------------------------------------------------------------
function setupContextMenus() {
  try {
    chrome.contextMenus.removeAll(() => {
      chrome.contextMenus.create({
        id: "yoinkdl_root",
        title: "YoinkDL",
        contexts: ["page", "link", "video", "audio"]
      });
      chrome.contextMenus.create({
        id: "yoinkdl_dl_now",
        parentId: "yoinkdl_root",
        title: "⬇ Завантажити одразу (у фоні)",
        contexts: ["page", "link", "video", "audio"]
      });
      chrome.contextMenus.create({
        id: "yoinkdl_dl_telegram",
        parentId: "yoinkdl_root",
        title: "✈ Завантажити → В Telegram",
        contexts: ["page", "link", "video", "audio"]
      });
      chrome.contextMenus.create({
        id: "yoinkdl_queue",
        parentId: "yoinkdl_root",
        title: "📥 Додати в чергу",
        contexts: ["page", "link", "video", "audio"]
      });
      chrome.contextMenus.create({
        id: "yoinkdl_open",
        parentId: "yoinkdl_root",
        title: "🖥 Відкрити в YoinkDL",
        contexts: ["page", "link", "video", "audio"]
      });
    });
  } catch (_) {}
}

chrome.runtime.onInstalled.addListener(() => {
  setupContextMenus();
});

chrome.runtime.onStartup.addListener(() => {
  setupContextMenus();
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  let rawCandidate = info.linkUrl || "";
  if (!rawCandidate) {
    rawCandidate = info.pageUrl || (tab && tab.url) || info.srcUrl || "";
  }
  const resolved = await resolveEffectiveTabUrl(tab, rawCandidate);
  const targetUrl = resolved.url;
  if (!targetUrl.startsWith("http://") && !targetUrl.startsWith("https://")) {
    return;
  }

  const saved = await chrome.storage.local.get(["yoinkFormat", "yoinkToCache"]);
  const fmt = saved.yoinkFormat || "video";
  const toCache = Boolean(saved.yoinkToCache);

  if (info.menuItemId === "yoinkdl_dl_now") {
    await startBackgroundDownload(targetUrl, fmt, false, toCache);
  } else if (info.menuItemId === "yoinkdl_dl_telegram") {
    await startBackgroundDownload(targetUrl, fmt, true, toCache);
  } else if (info.menuItemId === "yoinkdl_queue") {
    const res = await sendHostCommand("add_to_queue", { url: targetUrl, format: fmt, to_cache: toCache }, 8000);
    updateBadge(res.ok ? "+1" : "!", res.ok ? "#0EA5E9" : "#DC2626");
    setTimeout(() => {
      if (dlState.status !== "downloading") updateBadge("", "#6366F1");
    }, 3000);
  } else if (info.menuItemId === "yoinkdl_open") {
    await sendHostCommand("open_in_app", { url: targetUrl, format: fmt }, 8000);
  }
});

// ----------------------------------------------------------------------
// Обробка запитів від popup.js
// ----------------------------------------------------------------------
chrome.runtime.onMessage.addListener((req, _sender, sendResponse) => {
  if (!req || typeof req !== "object") return false;

  (async () => {
    if (req.action === "resolve_tab_url") {
      try {
        const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
        const activeTab = (tabs && tabs[0]) ? tabs[0] : null;
        const resolved = await resolveEffectiveTabUrl(activeTab, activeTab ? activeTab.url : "");
        sendResponse({ ok: true, ...resolved });
      } catch (e) {
        sendResponse({ ok: false, url: "", tiktokResolved: false });
      }
      return;
    }

    if (req.action === "clear_error") {
      if (dlState.status === "error" || dlState.status === "cancelled") {
        resetIdleStateObject();
        updateBadge("", "#6366F1");
        await persistState();
      } else if (dlState.status !== "downloading") {
        updateBadge("", "#6366F1");
      }
      sendResponse({ ok: true, state: dlState });
      return;
    }

    if (req.action === "get_state") {
      const currentTabUrl = String(req.activeUrl || "").trim();
      // Автоматично прибираємо старий бейдж завершення/помилки та скидаємо помилку зі старої вкладки
      if (dlState.status !== "downloading") {
        updateBadge("", "#6366F1");
      }
      if (
        (dlState.status === "error" || dlState.status === "cancelled") &&
        currentTabUrl &&
        dlState.url &&
        currentTabUrl !== dlState.url
      ) {
        resetIdleStateObject();
        await persistState();
      }

      const pingRes = await sendHostCommand("ping", {}, 2000);
      sendResponse({
        state: dlState,
        hostConnected: Boolean(pingRes && pingRes.ok),
        hostVersion: (pingRes && pingRes.version) || "",
        appRunning: Boolean(pingRes && pingRes.app_running),
        hostError: (pingRes && !pingRes.ok) ? pingRes.error : ""
      });
      return;
    }

    if (req.action === "download_now") {
      const res = await startBackgroundDownload(
        req.url,
        req.format,
        Boolean(req.autoSendTelegram),
        Boolean(req.to_cache)
      );
      sendResponse(res);
      return;
    }

    if (req.action === "cancel") {
      activeDownloadReqId = null;
      activeAutoTelegram = false;
      const res = await sendHostCommand("cancel", {}, 5000);
      dlState.status = "cancelled";
      dlState.percent = 0;
      dlState.speed = "";
      dlState.eta = "";
      dlState.error = "";
      dlState.statusText = "Скасовано. Тимчасові файли видалено.";
      updateBadge("", "#6366F1");
      await persistState();
      scheduleIdlePortDisconnect(250);
      sendResponse(res);
      return;
    }

    if (req.action === "reveal_file") {
      const res = await sendHostCommand("reveal_file", { filepath: req.filepath || dlState.filepath }, 5000);
      sendResponse(res);
      return;
    }

    if (req.action === "copy_file") {
      const res = await sendHostCommand("copy_file", { filepath: req.filepath || dlState.filepath }, 6000);
      if (res && res.ok && res.message) {
        dlState.statusText = res.message;
        await persistState();
      }
      sendResponse(res);
      return;
    }

    if (req.action === "send_to_telegram") {
      const res = await sendHostCommand("send_to_telegram", { filepath: req.filepath || dlState.filepath }, 7000);
      if (res && res.ok && res.message) {
        dlState.statusText = res.message;
        await persistState();
      }
      sendResponse(res);
      return;
    }

    if (req.action === "save_cached_file") {
      const res = await sendHostCommand("save_cached_file", { filepath: req.filepath || dlState.filepath }, 8000);
      if (res && res.ok) {
        if (res.filepath) {
          dlState.filepath = res.filepath;
          const parts = String(res.filepath).split(/[\\/]/);
          dlState.filename = parts[parts.length - 1] || dlState.filename;
        }
        dlState.in_cache = false;
        dlState.statusText = "Збережено в папку";
        await persistState();
      }
      sendResponse(res);
      return;
    }

    if (req.action === "add_to_queue") {
      const res = await sendHostCommand(
        "add_to_queue",
        { url: req.url, format: req.format, to_cache: Boolean(req.to_cache) },
        8000
      );
      if (res && res.ok) {
        dlState.status = "idle";
        dlState.error = "";
        dlState.statusText = res.message || "Додано в чергу YoinkDL!";
      } else {
        dlState.statusText = (res && res.error) || "Помилка додавання в чергу.";
      }
      await persistState();
      sendResponse(res);
      return;
    }

    if (req.action === "open_in_app") {
      const res = await sendHostCommand("open_in_app", { url: req.url, format: req.format }, 8000);
      sendResponse(res);
      return;
    }

    sendResponse({ ok: false, error: "Невідома дія" });
  })();

  return true;
});
