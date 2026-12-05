// YoinkDL v11.2 — Popup UI (підтримка стрічки TikTok, кеш-режиму, відправки в Telegram та автоскидання старих помилок)

const urlInput = document.getElementById("urlInput");
const tiktokBadge = document.getElementById("tiktokBadge");
const pasteBtn = document.getElementById("pasteBtn");
const segBtns = Array.from(document.querySelectorAll(".seg-btn"));
const cacheModeToggle = document.getElementById("cacheModeToggle");
const downloadNowBtn = document.getElementById("downloadNowBtn");
const downloadTelegramBtn = document.getElementById("downloadTelegramBtn");
const queueBtn = document.getElementById("queueBtn");
const openAppBtn = document.getElementById("openAppBtn");
const hostBadge = document.getElementById("hostBadge");
const statusText = document.getElementById("statusText");
const statsText = document.getElementById("statsText");
const progressFill = document.getElementById("progressFill");
const cancelRow = document.getElementById("cancelRow");
const cancelBtn = document.getElementById("cancelBtn");
const resultActionsRow = document.getElementById("resultActionsRow");
const revealBtn = document.getElementById("revealBtn");
const copyFileBtn = document.getElementById("copyFileBtn");
const sendTelegramBtn = document.getElementById("sendTelegramBtn");
const saveToFolderBtn = document.getElementById("saveToFolderBtn");

let currentFormat = "video";
let cacheModeEnabled = false;
let lastFilepath = "";
let lastInCache = false;
let lastRenderedStatus = "idle";

function setFormatUI(fmt) {
  currentFormat = ["video", "mp3", "m4a"].includes(fmt) ? fmt : "video";
  for (const btn of segBtns) {
    btn.classList.toggle("active", btn.dataset.fmt === currentFormat);
  }
}

for (const btn of segBtns) {
  btn.addEventListener("click", () => {
    setFormatUI(btn.dataset.fmt);
    chrome.storage.local.set({ yoinkFormat: currentFormat });
  });
}

if (cacheModeToggle) {
  cacheModeToggle.addEventListener("change", () => {
    cacheModeEnabled = Boolean(cacheModeToggle.checked);
    chrome.storage.local.set({ yoinkToCache: cacheModeEnabled });
  });
}

function clearStaleErrorOnUrlChange() {
  tiktokBadge.classList.add("hidden");
  if (lastRenderedStatus === "error" || lastRenderedStatus === "cancelled") {
    lastRenderedStatus = "idle";
    statusText.textContent = "Готово до роботи";
    statusText.className = "status-text";
    statusText.title = "";
    statsText.textContent = "";
    progressFill.style.width = "0%";
    chrome.runtime.sendMessage({ action: "clear_error" }, () => {});
  }
}

urlInput.addEventListener("input", clearStaleErrorOnUrlChange);

pasteBtn.addEventListener("click", async () => {
  try {
    const txt = await navigator.clipboard.readText();
    if (txt && txt.trim()) {
      urlInput.value = txt.trim();
      clearStaleErrorOnUrlChange();
      urlInput.focus();
    }
  } catch (_) {
    urlInput.focus();
  }
});

function renderState(st) {
  if (!st) return;
  lastRenderedStatus = st.status || "idle";
  const isDl = st.status === "downloading";
  downloadNowBtn.disabled = isDl;
  downloadTelegramBtn.disabled = isDl;

  statusText.className = "status-text";
  if (st.status === "done") statusText.classList.add("ok");
  else if (st.status === "error") statusText.classList.add("err");
  else if (st.status === "cancelled") statusText.classList.add("warn");

  statusText.textContent = st.statusText || "Готово до роботи";
  statusText.title = st.statusText || "";

  const pct = Math.max(0, Math.min(100, Number(st.percent || 0)));
  progressFill.style.width = `${pct}%`;

  const statsParts = [];
  if (isDl || (st.status === "done" && pct > 0)) statsParts.push(`${pct.toFixed(isDl ? 1 : 0)}%`);
  if (isDl && st.speed) statsParts.push(st.speed);
  if (isDl && st.eta) statsParts.push(`ETA ${st.eta}`);
  statsText.textContent = statsParts.join(" · ");

  lastFilepath = st.filepath || "";
  lastInCache = Boolean(st.in_cache);
  const showCancel = isDl;
  const showResults = !isDl && st.status === "done" && Boolean(lastFilepath);

  cancelRow.classList.toggle("hidden", !showCancel);
  resultActionsRow.classList.toggle("hidden", !showResults);
  if (saveToFolderBtn) {
    saveToFolderBtn.classList.toggle("hidden", !(showResults && lastInCache));
  }
}

async function initPopup() {
  const saved = await chrome.storage.local.get(["yoinkFormat", "yoinkToCache"]);
  if (saved && saved.yoinkFormat) {
    setFormatUI(saved.yoinkFormat);
  }
  cacheModeEnabled = Boolean(saved && saved.yoinkToCache);
  if (cacheModeToggle) {
    cacheModeToggle.checked = cacheModeEnabled;
  }

  // 1. Визначаємо URL активної вкладки (а для стрічки tiktok.com/ — точний URL активного відео в DOM)
  let resolvedActiveUrl = "";
  try {
    const resTab = await new Promise((resolve) => {
      chrome.runtime.sendMessage({ action: "resolve_tab_url" }, (r) => {
        resolve(r || { ok: false, url: "" });
      });
    });
    if (resTab && resTab.url && (resTab.url.startsWith("http://") || resTab.url.startsWith("https://"))) {
      resolvedActiveUrl = resTab.url;
      urlInput.value = resolvedActiveUrl;
      tiktokBadge.classList.toggle("hidden", !resTab.tiktokResolved);
    }
  } catch (_) {}

  // 2. Запитуємо актуальний стан (передаємо activeUrl, щоб стара помилка з іншої вкладки автоматично скинулася)
  chrome.runtime.sendMessage({ action: "get_state", activeUrl: resolvedActiveUrl }, (resp) => {
    if (chrome.runtime.lastError || !resp) {
      hostBadge.textContent = "Немає зв'язку";
      hostBadge.className = "badge badge-warn";
      return;
    }

    if (resp.hostConnected) {
      hostBadge.textContent = resp.appRunning ? "У треї / Активний ✓" : "Автономний ✓";
      hostBadge.className = "badge badge-ok";
    } else {
      hostBadge.textContent = "Не підключено";
      hostBadge.className = "badge badge-warn";
      if (resp.hostError) {
        statusText.textContent = resp.hostError;
        statusText.className = "status-text warn";
        statusText.title = resp.hostError;
      }
    }

    if (resp.state) {
      if (resp.state.status === "downloading" && resp.state.url && !urlInput.value) {
        urlInput.value = resp.state.url;
      }
      renderState(resp.state);
    }
  });
}

chrome.runtime.onMessage.addListener((msg) => {
  if (msg && msg.type === "YOINK_STATE" && msg.state) {
    renderState(msg.state);
  }
});

function triggerDownload(autoSendTelegram) {
  const url = urlInput.value.trim();
  if (!url) {
    statusText.textContent = "Вставте посилання для завантаження.";
    statusText.className = "status-text warn";
    urlInput.focus();
    return;
  }
  chrome.runtime.sendMessage(
    {
      action: "download_now",
      url,
      format: currentFormat,
      autoSendTelegram,
      to_cache: Boolean(cacheModeEnabled)
    },
    (res) => {
      if (res && !res.ok) {
        statusText.textContent = res.error || "Помилка запуску";
        statusText.className = "status-text err";
      } else if (res && res.state) {
        renderState(res.state);
      }
    }
  );
}

downloadNowBtn.addEventListener("click", () => triggerDownload(false));
downloadTelegramBtn.addEventListener("click", () => triggerDownload(true));

queueBtn.addEventListener("click", () => {
  const url = urlInput.value.trim();
  if (!url) {
    statusText.textContent = "Вставте посилання для додавання в чергу.";
    statusText.className = "status-text warn";
    urlInput.focus();
    return;
  }
  queueBtn.disabled = true;
  statusText.textContent = "Додавання в чергу YoinkDL...";
  statusText.className = "status-text";
  chrome.runtime.sendMessage(
    {
      action: "add_to_queue",
      url,
      format: currentFormat,
      to_cache: Boolean(cacheModeEnabled)
    },
    (res) => {
    queueBtn.disabled = false;
    if (res && res.ok) {
      statusText.textContent = res.message || "Додано в чергу YoinkDL!";
      statusText.className = "status-text ok";
    } else {
      statusText.textContent = (res && res.error) || "Не вдалося додати в чергу.";
      statusText.className = "status-text err";
    }
  });
});

openAppBtn.addEventListener("click", () => {
  const url = urlInput.value.trim();
  if (!url) {
    statusText.textContent = "Вставте посилання для відкриття в YoinkDL.";
    statusText.className = "status-text warn";
    urlInput.focus();
    return;
  }
  openAppBtn.disabled = true;
  statusText.textContent = "Відкриття у вікні YoinkDL...";
  statusText.className = "status-text";
  chrome.runtime.sendMessage({ action: "open_in_app", url, format: currentFormat }, (res) => {
    openAppBtn.disabled = false;
    if (res && res.ok) {
      window.close();
    } else {
      statusText.textContent = (res && res.error) || "Не вдалося відкрити YoinkDL.";
      statusText.className = "status-text err";
    }
  });
});

cancelBtn.addEventListener("click", () => {
  cancelBtn.disabled = true;
  chrome.runtime.sendMessage({ action: "cancel" }, () => {
    cancelBtn.disabled = false;
  });
});

revealBtn.addEventListener("click", () => {
  if (!lastFilepath) return;
  chrome.runtime.sendMessage({ action: "reveal_file", filepath: lastFilepath });
});

copyFileBtn.addEventListener("click", () => {
  if (!lastFilepath) return;
  copyFileBtn.disabled = true;
  const origTxt = copyFileBtn.textContent;
  chrome.runtime.sendMessage({ action: "copy_file", filepath: lastFilepath }, (res) => {
    copyFileBtn.disabled = false;
    if (res && res.ok) {
      copyFileBtn.textContent = "✓ Скопійовано";
      statusText.textContent = res.message || "Файл скопійовано в буфер (Ctrl+V)!";
      statusText.className = "status-text ok";
      setTimeout(() => {
        copyFileBtn.textContent = origTxt;
      }, 1600);
    } else {
      statusText.textContent = (res && res.error) || "Не вдалося скопіювати файл.";
      statusText.className = "status-text err";
    }
  });
});

sendTelegramBtn.addEventListener("click", () => {
  if (!lastFilepath) return;
  sendTelegramBtn.disabled = true;
  chrome.runtime.sendMessage({ action: "send_to_telegram", filepath: lastFilepath }, (res) => {
    sendTelegramBtn.disabled = false;
    if (res && res.ok) {
      statusText.textContent = res.message || "Файл скопійовано! Натисніть Ctrl+V у Telegram.";
      statusText.className = "status-text ok";
    } else {
      statusText.textContent = (res && res.error) || "Не вдалося передати файл у Telegram.";
      statusText.className = "status-text err";
    }
  });
});

if (saveToFolderBtn) {
  saveToFolderBtn.addEventListener("click", () => {
    if (!lastFilepath) return;
    saveToFolderBtn.disabled = true;
    chrome.runtime.sendMessage({ action: "save_cached_file", filepath: lastFilepath }, (res) => {
      saveToFolderBtn.disabled = false;
      if (res && res.ok) {
        if (res.filepath) {
          lastFilepath = res.filepath;
        }
        lastInCache = false;
        saveToFolderBtn.classList.add("hidden");
        statusText.textContent = "Збережено в папку";
        statusText.title = "Збережено в папку";
        statusText.className = "status-text ok";
      } else {
        statusText.textContent = (res && res.error) || "Не вдалося зберегти файл у папку.";
        statusText.className = "status-text err";
      }
    });
  });
}

initPopup();
