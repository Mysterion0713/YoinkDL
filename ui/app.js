/* YoinkDL v10.0 — Frontend Controller (Pure ES6, PyWebView Bridge) */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);

  // ---------------------------------------------------------------------------
  // State
  // ---------------------------------------------------------------------------
  const state = {
    appVersion: "10.0",
    githubRepoUrl: "https://github.com/Mysterion0713/YoinkDL",
    wingetCmd: "winget install Gyan.FFmpeg",
    isFrozen: false,
    options: {
      mode_video: "🎬 Відео (MP4 · H.264)",
      mode_audio: "🎵 Аудіо",
      video_qualities: ["Оригінал", "1080p", "720p", "480p", "360p"],
      quality_steps: ["360p", "480p", "720p", "1080p", "Оригінал"],
      audio_qualities: ["MP3 · 320 kbps", "MP3 · 192 kbps", "Оригінал (M4A)"],
      clip_outputs: ["MP4", "GIF", "Стиснути ≤ 10 МБ"],
      cookies: ["Без cookies", "Chrome", "Opera", "Firefox"],
      templates: ["Назва", "Автор — Назва", "Дата — Назва"],
      speeds: ["Без обмежень", "2 МБ/с", "5 МБ/с", "10 МБ/с"],
      parallels: ["1", "2", "3"],
    },
    config: {},
    history: [],
    queue: [],
    ffmpeg: { found: false, hw_encoder: "" },
    nativeHost: { registered: false, detail: "" },
    updateInfo: null,
    isBusy: false,
    isDownloading: false,
    isInspecting: false,
    isFfplayActive: false,
    isLocalFile: false,
    localAudioOnly: false,
    isGallery: false,
    isLive: false,
    hasVideoStream: false,
    previewDuration: 0,
    clipRangeUserEdited: false,
    lastDownloadedFile: "",
    lastDownloadedInCache: false,
    cacheStats: { count: 0, bytes: 0 },
    activeTab: "log",
    logCollapsed: true,
    advancedOpen: false,
    hasUnreadLogError: false,
    logLinesCount: 0,
    clipOutputMode: "MP4",
    estimateTimer: null,
    activeFrameTimer: null,
    configSaveTimer: null,
    pendingConfigPatch: {},
    confirmResolver: null,
    dragDepth: 0,
  };

  // ---------------------------------------------------------------------------
  // Safe PyWebView API wrapper
  // ---------------------------------------------------------------------------
  function getApi() {
    return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
  }

  async function callApi(method, ...args) {
    const api = getApi();
    if (!api || typeof api[method] !== "function") {
      return null;
    }
    try {
      return await api[method](...args);
    } catch (err) {
      console.error(`[YoinkDL API error] ${method}:`, err);
      return null;
    }
  }

  // ---------------------------------------------------------------------------
  // Timecode helpers
  // ---------------------------------------------------------------------------
  function formatTimecode(sec, withTenths = true) {
    const clamped = Math.max(0, Number(sec) || 0);
    const totalTenths = Math.round(clamped * 10);
    const tenths = totalTenths % 10;
    const totalSec = Math.floor(totalTenths / 10);
    const h = Math.floor(totalSec / 3600);
    const m = Math.floor((totalSec % 3600) / 60);
    const s = totalSec % 60;
    const base = `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    return withTenths ? `${base}.${tenths}` : base;
  }

  function formatShortTime(sec) {
    const totalSec = Math.max(0, Math.floor(Number(sec) || 0));
    const h = Math.floor(totalSec / 3600);
    const m = Math.floor((totalSec % 3600) / 60);
    const s = totalSec % 60;
    if (h > 0) {
      return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    }
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function parseTimecode(raw) {
    const s = String(raw || "").trim().replace(",", ".");
    if (!s) return null;
    const parts = s.split(":").map((p) => p.trim());
    if (parts.some((p) => p === "")) return null;
    if (parts.length === 1) {
      const n = Number(parts[0]);
      return Number.isFinite(n) && n >= 0 ? n : null;
    }
    if (parts.length === 2) {
      const m = Number(parts[0]);
      const sec = Number(parts[1]);
      if (Number.isInteger(m) && Number.isFinite(sec) && m >= 0 && sec >= 0 && sec < 60) {
        return m * 60 + sec;
      }
      return null;
    }
    if (parts.length === 3) {
      const h = Number(parts[0]);
      const m = Number(parts[1]);
      const sec = Number(parts[2]);
      if (
        Number.isInteger(h) &&
        Number.isInteger(m) &&
        Number.isFinite(sec) &&
        h >= 0 &&
        m >= 0 &&
        m < 60 &&
        sec >= 0 &&
        sec < 60
      ) {
        return h * 3600 + m * 60 + sec;
      }
      return null;
    }
    return null;
  }

  function isAudioMode() {
    return getCurrentMode() === state.options.mode_audio;
  }

  function getCurrentMode() {
    const active = document.querySelector("#modeSegment .seg-btn.active");
    return active ? active.dataset.mode : state.options.mode_video;
  }

  function looksLikeLocalPath(text) {
    const s = String(text || "").trim().replace(/^["']|["']$/g, "");
    return /^[a-zA-Z]:[\\/]/.test(s) || /^\\\\[^\\]/.test(s);
  }

  function computeDefaultClipRange(duration, startHint = 0) {
    const dur = Math.max(0, Number(duration) || 0);
    if (dur <= 0) {
      return { start: 0, end: null };
    }
    const minGap = 0.2;
    const rawHint = Math.max(0, Number(startHint) || 0);
    const start = rawHint > 0 && rawHint < dur - minGap ? Math.round(rawHint * 10) / 10 : 0;
    const rawEnd = dur <= 60 ? dur : Math.min(dur, start + 10);
    const end = Math.min(dur, Math.max(rawEnd, Math.min(dur, start + minGap)));
    return { start, end };
  }

  function updateTimelineModeUI() {
    const unknownDur = !state.isGallery && !state.isLive && state.previewDuration <= 0;
    $("filmstripTimeline").classList.toggle("hidden", unknownDur);
    $("timelineUnknownHint").classList.toggle("hidden", !unknownDur);
  }

  // ---------------------------------------------------------------------------
  // 60-144 FPS Interactive Telegram-style Filmstrip Timeline
  // ---------------------------------------------------------------------------
  class TelegramFilmstripTimeline {
    constructor() {
      this.root = $("filmstripTimeline");
      this.ruler = $("timelineRuler");
      this.track = $("timelineTrack");
      this.tiles = $("timelineTiles");
      this.dimLeft = $("timelineDimLeft");
      this.dimRight = $("timelineDimRight");
      this.selection = $("timelineSelection");
      this.handleLeft = $("handleLeft");
      this.handleRight = $("handleRight");
      this.playhead = $("timelinePlayhead");

      this.duration = 0;
      this.startSec = 0;
      this.endSec = null;
      this.playheadSec = 0;
      this.minGap = 0.2;

      this.dragTarget = null; // "left" | "right" | "playhead"
      this.rafPending = false;

      this._bindEvents();
      this.render();
    }

    _bindEvents() {
      const startDrag = (target, ev) => {
        if (this.duration <= 0) return;
        ev.preventDefault();
        ev.stopPropagation();
        this.dragTarget = target;
        if (target === "left") this.handleLeft.classList.add("dragging");
        if (target === "right") this.handleRight.classList.add("dragging");
        if (this.track.setPointerCapture && ev.pointerId !== undefined) {
          try { this.track.setPointerCapture(ev.pointerId); } catch (_) {}
        }
        this._updateFromClientX(ev.clientX, false);
      };

      this.handleLeft.addEventListener("pointerdown", (e) => startDrag("left", e));
      this.handleRight.addEventListener("pointerdown", (e) => startDrag("right", e));
      this.playhead.addEventListener("pointerdown", (e) => startDrag("playhead", e));

      this.track.addEventListener("pointerdown", (e) => {
        if (this.duration <= 0) return;
        if (e.target.closest(".timeline-handle") || e.target.closest(".timeline-playhead")) return;
        startDrag("playhead", e);
      });

      this.track.addEventListener("pointermove", (e) => {
        if (!this.dragTarget) return;
        this._updateFromClientX(e.clientX, false);
      });

      const endDrag = (e) => {
        if (!this.dragTarget) return;
        const target = this.dragTarget;
        this.dragTarget = null;
        this.handleLeft.classList.remove("dragging");
        this.handleRight.classList.remove("dragging");
        if (this.track.releasePointerCapture && e.pointerId !== undefined) {
          try { this.track.releasePointerCapture(e.pointerId); } catch (_) {}
        }
        this._requestActiveFrame(target, true);
        scheduleSizeEstimate();
      };

      this.track.addEventListener("pointerup", endDrag);
      this.track.addEventListener("pointercancel", endDrag);

      this.root.addEventListener("keydown", (e) => {
        if (this.duration <= 0) return;
        const step = e.shiftKey ? 5.0 : 0.5;
        if (e.key === "ArrowLeft") {
          e.preventDefault();
          this.playheadSec = Math.max(this.startSec, this.playheadSec - step);
          this.scheduleRender();
          this._requestActiveFrame("playhead", false);
        } else if (e.key === "ArrowRight") {
          e.preventDefault();
          this.playheadSec = Math.min(this.endSec, this.playheadSec + step);
          this.scheduleRender();
          this._requestActiveFrame("playhead", false);
        }
      });
    }

    _updateFromClientX(clientX, immediateFrame) {
      const rect = this.track.getBoundingClientRect();
      if (rect.width <= 0 || this.duration <= 0) return;
      state.clipRangeUserEdited = true;
      const frac = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
      const sec = Math.round(frac * this.duration * 10) / 10;

      if (this.dragTarget === "left") {
        this.startSec = Math.max(0, Math.min(sec, this.endSec - this.minGap));
        this.playheadSec = this.startSec;
      } else if (this.dragTarget === "right") {
        this.endSec = Math.min(this.duration, Math.max(sec, this.startSec + this.minGap));
        this.playheadSec = this.endSec;
      } else if (this.dragTarget === "playhead") {
        this.playheadSec = Math.max(this.startSec, Math.min(this.endSec, sec));
      }

      this.scheduleRender();
      syncTimecodeInputsFromTimeline();
      this._requestActiveFrame(this.dragTarget, immediateFrame);
      scheduleSizeEstimate();
    }

    _requestActiveFrame(which, immediate) {
      if (!state.hasVideoStream || state.isGallery || isAudioMode()) return;
      const seek = which === "left" ? this.startSec : which === "right" ? this.endSec : this.playheadSec;
      const label = which === "left" ? "start" : which === "right" ? "end" : "playhead";
      clearTimeout(state.activeFrameTimer);
      if (immediate) {
        callApi("extract_active_frame", seek, label);
      } else {
        state.activeFrameTimer = setTimeout(() => {
          callApi("extract_active_frame", seek, label);
        }, 115);
      }
    }

    setDuration(dur, initialStart = 0, initialEnd = null) {
      this.duration = Math.max(0, Number(dur) || 0);
      if (this.duration > 0) {
        const defRange = computeDefaultClipRange(this.duration, initialStart || 0);
        const startVal = initialStart > 0 && initialStart < this.duration - this.minGap
          ? initialStart
          : defRange.start;
        const endVal = initialEnd !== null ? initialEnd : defRange.end;
        this.startSec = Math.max(0, Math.min(startVal, Math.max(0, this.duration - this.minGap)));
        this.endSec = Math.min(this.duration, Math.max(this.startSec + this.minGap, Math.min(Number(endVal) || this.duration, this.duration)));
        this.playheadSec = this.startSec;
      } else {
        this.startSec = 0;
        this.endSec = null;
        this.playheadSec = 0;
      }
      this._renderRuler();
      this.render();
      syncTimecodeInputsFromTimeline();
      updateTimelineModeUI();
      updateClipDurationBadge();
    }

    setRange(startSec, endSec) {
      if (this.duration > 0) {
        const s = Math.max(0, Math.min(startSec, Math.max(0, this.duration - this.minGap)));
        const e = Math.min(this.duration, Math.max(endSec, s + this.minGap));
        this.startSec = s;
        this.endSec = e;
        this.playheadSec = Math.max(s, Math.min(e, this.playheadSec));
      } else {
        this.startSec = Math.max(0, startSec);
        this.endSec = Math.max(this.startSec + this.minGap, endSec);
        this.playheadSec = this.startSec;
      }
      this.render();
      updateClipDurationBadge();
    }

    setTiles(dataUris) {
      this.tiles.innerHTML = "";
      if (Array.isArray(dataUris) && dataUris.length > 0) {
        for (const uri of dataUris) {
          const img = document.createElement("img");
          img.src = uri;
          img.alt = "";
          img.draggable = false;
          this.tiles.appendChild(img);
        }
      } else {
        const ph = document.createElement("div");
        ph.className = "timeline-tiles-placeholder";
        ph.textContent = this.duration > 0
          ? (isAudioMode() ? "Аудіо-таймлайн — перетягуйте межі для точного обрізання" : "Генерація кіноплівки...")
          : "Оберіть відео або аудіо для кіноплівки";
        this.tiles.appendChild(ph);
      }
    }

    _renderRuler() {
      this.ruler.innerHTML = "";
      if (this.duration <= 0) return;
      const ticks = 5;
      for (let i = 0; i < ticks; i++) {
        const sp = document.createElement("span");
        sp.textContent = formatShortTime((this.duration * i) / (ticks - 1));
        this.ruler.appendChild(sp);
      }
    }

    scheduleRender() {
      if (this.rafPending) return;
      this.rafPending = true;
      requestAnimationFrame(() => {
        this.rafPending = false;
        this.render();
      });
    }

    render() {
      if (this.duration <= 0) {
        this.dimLeft.style.width = "0%";
        this.dimRight.style.width = "0%";
        this.selection.style.left = "0%";
        this.selection.style.width = "100%";
        this.playhead.style.left = "0%";
        updateClipDurationBadge();
        return;
      }
      const dur = this.duration;
      const endVal = this.endSec !== null ? Math.min(dur, this.endSec) : dur;
      const leftPct = Math.max(0, Math.min(100, (this.startSec / dur) * 100));
      const rightPct = Math.max(leftPct, Math.min(100, (endVal / dur) * 100));
      const playPct = Math.max(0, Math.min(100, (this.playheadSec / dur) * 100));

      this.dimLeft.style.width = `${leftPct}%`;
      this.dimRight.style.width = `${Math.max(0, 100 - rightPct)}%`;
      this.selection.style.left = `${leftPct}%`;
      this.selection.style.width = `${Math.max(0.5, rightPct - leftPct)}%`;
      this.playhead.style.left = `${playPct}%`;
      updateClipDurationBadge();
    }
  }

  const timeline = new TelegramFilmstripTimeline();

  function syncTimecodeInputsFromTimeline() {
    $("clipStartInput").value = formatTimecode(timeline.startSec, true);
    if (timeline.duration > 0 && timeline.endSec !== null) {
      $("clipEndInput").value = formatTimecode(Math.min(timeline.duration, timeline.endSec), true);
    } else if (timeline.endSec !== null) {
      $("clipEndInput").value = formatTimecode(timeline.endSec, true);
    } else {
      $("clipEndInput").value = "";
    }
    updateClipDurationBadge();
  }

  function formatPreciseDuration(sec) {
    const clamped = Math.max(0, Number(sec) || 0);
    const totalTenths = Math.round(clamped * 10);
    const tenths = totalTenths % 10;
    const totalSec = Math.floor(totalTenths / 10);
    const h = Math.floor(totalSec / 3600);
    const m = Math.floor((totalSec % 3600) / 60);
    const s = totalSec % 60;
    if (h > 0) {
      return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}.${tenths}`;
    }
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}.${tenths}`;
  }

  function updateClipDurationBadge() {
    const s = parseTimecode($("clipStartInput").value);
    const e = parseTimecode($("clipEndInput").value);
    const badge = $("clipDurationBadge");
    if (s !== null && e !== null && e > s) {
      const diff = e - s;
      badge.textContent = `Тривалість: ${formatPreciseDuration(diff)}`;
    } else {
      badge.textContent = "Тривалість: —";
    }
  }

  // ---------------------------------------------------------------------------
  // Config persistence (debounced)
  // ---------------------------------------------------------------------------
  function saveConfigPatch(patch) {
    Object.assign(state.config, patch);
    Object.assign(state.pendingConfigPatch, patch);
    clearTimeout(state.configSaveTimer);
    state.configSaveTimer = setTimeout(() => {
      const toSend = { ...state.pendingConfigPatch };
      state.pendingConfigPatch = {};
      callApi("save_config", toSend);
    }, 180);
  }

  function populateSelect(el, items, selected) {
    el.innerHTML = "";
    for (const val of items) {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = val;
      if (val === selected) opt.selected = true;
      el.appendChild(opt);
    }
    if (selected && el.value !== selected && items.length > 0) {
      el.value = items[0];
    }
  }

  function applyConfigToUI(cfg) {
    state.config = { ...cfg };

    setModeUI(cfg.mode || state.options.mode_video, false);
    populateSelect($("qualitySelect"), state.options.video_qualities, cfg.quality);
    populateSelect($("audioQualitySelect"), state.options.audio_qualities, cfg.audio_quality);
    populateSelect($("cookiesSelect"), state.options.cookies, cfg.cookies_browser);
    populateSelect($("templateSelect"), state.options.templates, cfg.filename_template);
    populateSelect($("speedSelect"), state.options.speeds, cfg.speed_limit);
    populateSelect($("parallelSelect"), state.options.parallels, String(cfg.parallel_downloads || "1"));

    $("overwriteCheck").checked = Boolean(cfg.overwrite);
    $("playlistCheck").checked = Boolean(cfg.playlist);
    $("muteCheck").checked = Boolean(cfg.mute_audio);
    $("soundFinishSwitch").checked = Boolean(cfg.sound_finish);
    $("autoCopySwitch").checked = Boolean(cfg.auto_copy_clipboard);
    $("cleanNamesSwitch").checked = Boolean(cfg.clean_filenames);
    $("sponsorblockSwitch").checked = Boolean(cfg.sponsorblock);
    $("gpuAccelSwitch").checked = Boolean(cfg.gpu_accel);
    $("fastCutSwitch").checked = Boolean(cfg.fast_cut);
    $("closeToTraySwitch").checked = Boolean(cfg.close_to_tray);
    $("cacheAutoCopySwitch").checked = cfg.cache_auto_copy !== undefined ? Boolean(cfg.cache_auto_copy) : true;
    const ttlVal = cfg.cache_ttl_hours !== undefined ? String(cfg.cache_ttl_hours) : "24";
    $("cacheTtlSelect").value = ["1", "6", "24", "0"].includes(ttlVal) ? ttlVal : "24";
    $("outputDirInput").value = cfg.output_dir || "";
    $("extraExtIdInput").value = cfg.extra_extension_id || "";

    setSaveTargetUI(Boolean(cfg.save_to_cache), false);
    setCookiesFileUI(cfg.cookies_file || "");
    setClipOutputUI(cfg.clip_output_mode || "MP4", false);
    syncQualitySliderFromSelect();
    updateCutModePill();

    state.logCollapsed = cfg.log_collapsed !== undefined ? Boolean(cfg.log_collapsed) : true;
    applyBottomPanelCollapseUI();
  }

  function setModeUI(mode, persist = true) {
    const audio = mode === state.options.mode_audio;
    document.querySelectorAll("#modeSegment .seg-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === mode);
    });
    $("qualitySelect").classList.toggle("hidden", audio);
    $("audioQualitySelect").classList.toggle("hidden", !audio);
    $("muteCheckWrap").classList.toggle("hidden", audio);
    $("clipOutputSegment").classList.toggle("hidden", audio);
    $("clipQualitySliderWrap").classList.toggle("hidden", audio);

    if (persist) {
      saveConfigPatch({ mode });
      scheduleSizeEstimate();
    }
  }

  function setClipOutputUI(clipOut, persist = true) {
    state.clipOutputMode = clipOut;
    document.querySelectorAll("#clipOutputSegment .seg-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.clipOut === clipOut);
    });
    if (persist) {
      saveConfigPatch({ clip_output_mode: clipOut });
      scheduleSizeEstimate();
    }
  }

  function syncQualitySliderFromSelect() {
    const steps = state.options.quality_steps || ["360p", "480p", "720p", "1080p", "Оригінал"];
    const q = $("qualitySelect").value;
    const idx = steps.indexOf(q);
    $("clipQualitySlider").value = idx >= 0 ? String(idx) : String(steps.length - 1);
    $("clipQualityLabel").textContent = q || "Оригінал";
  }

  function updateCutModePill() {
    const fast = $("fastCutSwitch").checked;
    const btn = $("cutModeToggleBtn");
    btn.classList.toggle("fast-mode", fast);
    btn.textContent = fast ? "⚡ Швидка (keyframe)" : "🎯 Точна (до кадру)";
  }

  function setSaveTargetUI(toCache, persist = true) {
    const isCache = Boolean(toCache);
    state.config.save_to_cache = isCache;
    document.querySelectorAll("#saveTargetSegment .seg-btn").forEach((btn) => {
      const target = btn.dataset.saveTarget === "cache";
      btn.classList.toggle("active", target === isCache);
    });

    const dirInput = $("outputDirInput");
    dirInput.classList.toggle("cache-dimmed", isCache);
    dirInput.disabled = isCache;
    if (isCache) {
      dirInput.value = "";
      dirInput.placeholder = "Тимчасовий кеш (для швидкого пересилу без засмічення диска)";
    } else {
      dirInput.placeholder = "";
      dirInput.value = state.config.output_dir || "";
    }

    $("pickDirBtn").classList.toggle("hidden", isCache);
    $("openDirBtn").classList.toggle("hidden", isCache);
    $("cacheInlineControls").classList.toggle("hidden", !isCache);

    if (persist) {
      saveConfigPatch({ save_to_cache: isCache });
    }
  }

  function formatCacheMb(bytes) {
    const b = Math.max(0, Number(bytes) || 0);
    if (b === 0) return "0 МБ";
    const mb = b / (1024 * 1024);
    if (mb < 0.1) return "<0.1 МБ";
    return `${mb.toFixed(1)} МБ`;
  }

  function updateCacheStatsUI(stats) {
    const count = Math.max(0, Number(stats && stats.count) || 0);
    const bytes = Math.max(0, Number(stats && stats.bytes) || 0);
    state.cacheStats = { count, bytes };
    const badge = $("cacheSizeBadge");
    badge.textContent = `Кеш: ${formatCacheMb(bytes)}`;
    badge.title = `Файлів у кеші: ${count} (${formatCacheMb(bytes)})`;
  }

  function setCookiesFileUI(pathStr) {
    const hasFile = Boolean(pathStr && pathStr.trim());
    $("clearCookiesFileBtn").classList.toggle("hidden", !hasFile);
    $("cookiesFileLabel").classList.toggle("hidden", !hasFile);
    if (hasFile) {
      const name = pathStr.split(/[\\/]/).pop();
      $("cookiesFileLabel").textContent = `Файл cookies: ${name}`;
      $("cookiesFileLabel").title = pathStr;
      $("cookiesSelect").value = "Без cookies";
    } else {
      $("cookiesFileLabel").textContent = "";
    }
  }

  function updateDownloadButtonUI() {
    const btn = $("downloadBtn");
    const icon = $("downloadBtnIcon");
    const label = $("downloadBtnLabel");

    if (state.isDownloading) {
      btn.classList.remove("btn-primary");
      btn.classList.add("btn-danger");
      btn.disabled = false;
      icon.textContent = "⏹";
      label.textContent = "Скасувати";
      $("addToQueueBtn").disabled = false;
      return;
    }

    btn.classList.remove("btn-danger");
    btn.classList.add("btn-primary");
    btn.disabled = state.isBusy;
    $("addToQueueBtn").disabled = state.isBusy;

    const rawUrl = $("urlInput").value.trim();
    const isLocal = state.isLocalFile || looksLikeLocalPath(rawUrl);
    if (isLocal) {
      icon.textContent = "⚙";
      label.textContent = "Обробити";
    } else {
      icon.textContent = "⬇";
      label.textContent = "Завантажити";
    }
  }

  function updateClearUrlBtn() {
    $("clearUrlBtn").classList.toggle("hidden", $("urlInput").value.length === 0);
    updateDownloadButtonUI();
  }

  function scheduleSizeEstimate() {
    clearTimeout(state.estimateTimer);
    state.estimateTimer = setTimeout(async () => {
      const res = await callApi(
        "estimate_size",
        getCurrentMode(),
        $("qualitySelect").value,
        $("muteCheck").checked,
        $("audioQualitySelect").value,
        $("clipCheck").checked,
        $("clipStartInput").value,
        $("clipEndInput").value,
        state.clipOutputMode
      );
      if (!res) return;
      if (res.size_str) {
        $("previewSize").textContent = `💾 ${res.size_str}`;
      }
      const clipBadge = $("clipSizeBadge");
      if (res.clip_size_str) {
        clipBadge.textContent = res.clip_size_str;
        clipBadge.classList.remove("hidden");
      } else {
        clipBadge.classList.add("hidden");
      }
    }, 90);
  }

  function collectTaskPayload() {
    return {
      url: $("urlInput").value.trim(),
      title: $("previewTitle").textContent !== "—" ? $("previewTitle").textContent : "",
      mode: getCurrentMode(),
      quality: $("qualitySelect").value,
      audio_quality: $("audioQualitySelect").value,
      mute_audio: $("muteCheck").checked,
      output_dir: state.config.save_to_cache ? (state.config.output_dir || "") : $("outputDirInput").value.trim(),
      save_to_cache: Boolean(state.config.save_to_cache),
      overwrite: $("overwriteCheck").checked,
      playlist: $("playlistCheck").checked,
      clip_enabled: state.isGallery ? false : $("clipCheck").checked,
      clip_start: $("clipStartInput").value.trim(),
      clip_end: $("clipEndInput").value.trim(),
      clip_output_mode: state.clipOutputMode,
      cookies_browser: $("cookiesSelect").value,
      cookies_file: state.config.cookies_file || "",
      sponsorblock: $("sponsorblockSwitch").checked,
      gpu_accel: $("gpuAccelSwitch").checked,
      fast_cut: $("fastCutSwitch").checked,
      filename_template: $("templateSelect").value,
      speed_limit: $("speedSelect").value,
      clean_filenames: $("cleanNamesSwitch").checked,
    };
  }

  // ---------------------------------------------------------------------------
  // Bottom Panel: Log & Queue
  // ---------------------------------------------------------------------------
  function applyBottomPanelCollapseUI() {
    const panel = $("bottomPanel");
    panel.classList.toggle("collapsed", state.logCollapsed);
    $("toggleBottomText").textContent = state.logCollapsed ? "Розгорнути ▾" : "Згорнути ▴";
    if (!state.logCollapsed) {
      state.hasUnreadLogError = false;
      panel.classList.remove("has-unread-error");
    }
  }

  function setBottomTab(tab) {
    state.activeTab = tab;
    $("tabLogBtn").classList.toggle("active", tab === "log");
    $("tabQueueBtn").classList.toggle("active", tab === "queue");
    $("logPane").classList.toggle("hidden", tab !== "log");
    $("queuePane").classList.toggle("hidden", tab !== "queue");
    $("clearLogBtn").classList.toggle("hidden", tab !== "log");
    const hasQueue = state.queue.length > 0;
    $("startQueueBtn").classList.toggle("hidden", tab !== "queue" || !hasQueue);
    $("clearQueueBtn").classList.toggle("hidden", tab !== "queue" || !hasQueue);
  }

  function appendLogLine(text, isError) {
    const pane = $("logPane");
    const div = document.createElement("div");
    div.className = "log-line";
    if (isError) {
      div.classList.add("log-error");
      if (state.logCollapsed) {
        state.hasUnreadLogError = true;
        $("bottomPanel").classList.add("has-unread-error");
      }
    } else if (text.startsWith("✓") || text.includes("успішно")) {
      div.classList.add("log-ok");
    } else if (text.startsWith("⚠") || text.startsWith("УВАГА")) {
      div.classList.add("log-warn");
    }
    div.textContent = text;
    pane.appendChild(div);
    state.logLinesCount += 1;
    if (state.logLinesCount > 600 && pane.firstChild) {
      pane.removeChild(pane.firstChild);
      state.logLinesCount -= 1;
    }
    pane.scrollTop = pane.scrollHeight;
  }

  function renderQueue(items) {
    state.queue = Array.isArray(items) ? items : [];
    $("queueCountBadge").textContent = String(state.queue.length);
    const list = $("queueList");
    list.innerHTML = "";
    $("queueEmpty").classList.toggle("hidden", state.queue.length > 0);
    setBottomTab(state.activeTab);

    for (const item of state.queue) {
      const row = document.createElement("div");
      row.className = "queue-item";

      const main = document.createElement("div");
      main.className = "queue-item-main";

      const title = document.createElement("div");
      title.className = "queue-item-title";
      title.textContent = item.title || item.url;
      title.title = item.url;

      const meta = document.createElement("div");
      meta.className = "queue-item-meta";

      const badge = document.createElement("span");
      badge.className = "meta-chip";
      badge.textContent = item.badge || item.mode;

      const status = document.createElement("span");
      status.textContent = item.status || "Очікує";
      if (String(item.status).startsWith("✓")) status.style.color = "#4ADE80";
      else if (String(item.status).startsWith("✕")) status.style.color = "#F87171";
      else if (String(item.status).startsWith("▶")) status.style.color = "#A5B4FC";

      meta.appendChild(badge);
      meta.appendChild(status);
      main.appendChild(title);
      main.appendChild(meta);

      const actions = document.createElement("div");
      actions.className = "queue-item-actions";

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-ghost btn-xs";
      delBtn.textContent = "✕";
      delBtn.title = "Видалити з черги";
      delBtn.addEventListener("click", () => callApi("remove_queue_item", item.item_id));
      actions.appendChild(delBtn);

      row.appendChild(main);
      row.appendChild(actions);
      list.appendChild(row);
    }
  }

  // ---------------------------------------------------------------------------
  // Modals (5 dark HTML modals, Esc/Enter support)
  // ---------------------------------------------------------------------------
  function openModal(id) {
    const el = $(id);
    if (!el) return;
    el.classList.remove("hidden");
  }

  function closeModal(id) {
    const el = $(id);
    if (!el) return;
    el.classList.add("hidden");
    if (id === "confirmModal" && state.confirmResolver) {
      const r = state.confirmResolver;
      state.confirmResolver = null;
      r(false);
    }
  }

  function closeTopModal() {
    const openModals = Array.from(document.querySelectorAll(".modal-backdrop:not(.hidden)"));
    if (openModals.length === 0) return false;
    closeModal(openModals[openModals.length - 1].id);
    return true;
  }

  function showConfirm(title, message, okText = "Підтвердити", danger = false) {
    return new Promise((resolve) => {
      state.confirmResolver = resolve;
      $("confirmModalTitle").textContent = title;
      $("confirmModalMessage").textContent = message;
      const okBtn = $("confirmOkBtn");
      okBtn.textContent = okText;
      okBtn.classList.toggle("btn-danger", danger);
      okBtn.classList.toggle("btn-primary", !danger);
      openModal("confirmModal");
      okBtn.focus();
    });
  }

  function renderHistoryModal() {
    const list = $("historyList");
    list.innerHTML = "";
    const items = state.history || [];
    $("historyEmpty").classList.toggle("hidden", items.length > 0);

    for (const item of items) {
      const row = document.createElement("div");
      row.className = "history-item";

      const main = document.createElement("div");
      main.className = "history-item-main";

      const title = document.createElement("div");
      title.className = "history-item-title";
      title.textContent = item.title || item.url;
      title.title = item.url;

      const meta = document.createElement("div");
      meta.className = "history-item-meta";
      const inCache = Boolean(item.in_cache);
      const fileExists = item.file_exists !== undefined ? Boolean(item.file_exists) : Boolean(item.filepath);
      let cacheMetaHtml = "";
      if (inCache && fileExists) {
        cacheMetaHtml = `<span class="meta-chip chip-cache">Кеш</span>`;
      } else if (inCache && !fileExists) {
        cacheMetaHtml = `<span class="history-cache-pruned">Очищено з кешу</span>`;
      }
      meta.innerHTML = `<span class="meta-chip">${escapeHtml(item.format || "")}</span>${cacheMetaHtml}<span>${escapeHtml(item.time || "")}</span>`;

      main.appendChild(title);
      main.appendChild(meta);

      const actions = document.createElement("div");
      actions.className = "history-item-actions";

      const useBtn = document.createElement("button");
      useBtn.type = "button";
      useBtn.className = "btn btn-secondary btn-xs";
      useBtn.textContent = "Підставити";
      useBtn.addEventListener("click", () => {
        $("urlInput").value = item.url || "";
        updateClearUrlBtn();
        closeModal("historyModal");
        if (item.url) callApi("inspect_source", item.url, true);
      });
      actions.appendChild(useBtn);

      if (item.filepath && (!inCache || fileExists)) {
        if (inCache && fileExists) {
          const saveBtn = document.createElement("button");
          saveBtn.type = "button";
          saveBtn.className = "btn btn-secondary btn-xs btn-save-cache";
          saveBtn.textContent = "💾 В папку";
          saveBtn.title = "Зберегти з кешу в постійну папку";
          saveBtn.addEventListener("click", async () => {
            const res = await callApi("save_cached_file_to_folder", item.filepath);
            if (res && res.ok) {
              const refreshed = await callApi("get_history");
              if (Array.isArray(refreshed)) state.history = refreshed;
              renderHistoryModal();
            }
          });
          actions.appendChild(saveBtn);
        }

        const showBtn = document.createElement("button");
        showBtn.type = "button";
        showBtn.className = "btn btn-ghost btn-xs";
        showBtn.textContent = "📂";
        showBtn.title = "Показати файл у Провіднику";
        showBtn.addEventListener("click", () => callApi("reveal_last_file", item.filepath));
        actions.appendChild(showBtn);

        const cpBtn = document.createElement("button");
        cpBtn.type = "button";
        cpBtn.className = "btn btn-ghost btn-xs";
        cpBtn.textContent = "📋";
        cpBtn.title = "Копіювати файл у буфер";
        cpBtn.addEventListener("click", () => callApi("copy_last_file", item.filepath));
        actions.appendChild(cpBtn);

        const tgBtn = document.createElement("button");
        tgBtn.type = "button";
        tgBtn.className = "btn btn-telegram btn-xs";
        tgBtn.textContent = "TG";
        tgBtn.title = "Скопіювати файл і відкрити Telegram";
        tgBtn.addEventListener("click", () => callApi("send_to_telegram", item.filepath));
        actions.appendChild(tgBtn);
      }

      row.appendChild(main);
      row.appendChild(actions);
      list.appendChild(row);
    }
  }

  function renderNativeHostStatus(st) {
    state.nativeHost = st || { registered: false, detail: "" };
    const box = $("nativeHostStatusBox");
    box.classList.toggle("ok", Boolean(state.nativeHost.registered));
    box.classList.toggle("warn", !state.nativeHost.registered);
    $("nativeHostStatusTitle").textContent = state.nativeHost.registered
      ? "✓ Native Messaging Host зареєстровано"
      : "⚠ Native Messaging Host ще не зареєстровано";
    $("nativeHostStatusDetail").textContent = state.nativeHost.detail || "";
  }

  function renderUpdateModal(info) {
    if (!info) return;
    state.updateInfo = info;
    $("updateVersionMeta").textContent = `Нова версія v${info.version_str} (поточна v${state.appVersion}) · ${info.asset_size_str || ""}`;
    $("updateChangelog").textContent = info.body || "Покращення стабільності та виправлення помилок.";
    $("updateProgressWrap").classList.add("hidden");
    $("updateErrorBox").classList.add("hidden");
    $("updateCancelBtn").classList.add("hidden");
    $("updateInstallBtn").classList.remove("hidden");
    $("updateInstallBtn").disabled = false;
    $("updateInstallBtn").textContent = info.is_frozen && info.asset_url ? "Оновити зараз" : "Завантажити з GitHub";
    $("updateLaterBtn").classList.remove("hidden");
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // ---------------------------------------------------------------------------
  // Python -> JS Event Dispatcher
  // ---------------------------------------------------------------------------
  function handleBackendEvent(eventType, payload = {}) {
    switch (eventType) {
      case "log":
        appendLogLine(payload.text || "", Boolean(payload.is_error));
        break;

      case "status": {
        const el = $("statusText");
        el.textContent = payload.text || "";
        el.className = `status-text tone-${payload.tone || "text"}`;
        break;
      }

      case "progress": {
        const bar = $("progressBar");
        if (payload.indeterminate) {
          bar.classList.add("indeterminate");
        } else {
          bar.classList.remove("indeterminate");
          bar.style.width = `${Math.max(0, Math.min(100, Number(payload.percent) || 0))}%`;
        }
        $("progressStats").textContent = payload.stats || "";
        const plChip = $("playlistCounter");
        if (payload.playlist_total > 1) {
          plChip.textContent = `Плейлист: ${payload.playlist_idx || 1} / ${payload.playlist_total}`;
          plChip.classList.remove("hidden");
        } else {
          plChip.classList.add("hidden");
        }
        break;
      }

      case "busy":
        state.isBusy = Boolean(payload.busy);
        state.isDownloading = Boolean(payload.downloading);
        $("updateYtdlpBtn").disabled = state.isBusy;
        $("inspectBtn").disabled = state.isBusy || state.isInspecting;
        updateDownloadButtonUI();
        break;

      case "ffmpeg_status": {
        state.ffmpeg = payload || { found: false };
        const badge = $("ffmpegBadge");
        if (state.ffmpeg.found) {
          badge.textContent = "FFmpeg ✓";
          badge.className = "status-pill pill-ok";
          badge.title = state.ffmpeg.path || "FFmpeg знайдено";
          $("ffmpegBanner").classList.add("hidden");
        } else {
          badge.textContent = "FFmpeg ✗";
          badge.className = "status-pill pill-err";
          badge.title = "FFmpeg не знайдено";
          $("ffmpegBanner").classList.remove("hidden");
        }
        const hwBadge = $("gpuEncoderBadge");
        if (state.ffmpeg.hw_encoder) {
          const shortEnc = String(state.ffmpeg.hw_encoder).replace("h264_", "").toUpperCase();
          hwBadge.textContent = shortEnc;
          hwBadge.classList.remove("hidden");
        } else {
          hwBadge.classList.add("hidden");
        }
        break;
      }

      case "inspect_state":
        state.isInspecting = Boolean(payload.inspecting);
        $("inspectBtn").disabled = state.isBusy || state.isInspecting;
        $("inspectBtnLabel").textContent = state.isInspecting ? "Пошук..." : "Перевірити";
        if (state.isInspecting) {
          $("previewCard").classList.remove("hidden");
          $("previewLoading").classList.remove("hidden");
          $("previewContent").classList.add("hidden");
          $("previewError").classList.add("hidden");
        } else {
          $("previewLoading").classList.add("hidden");
        }
        break;

      case "preview_error":
        $("previewCard").classList.remove("hidden");
        $("previewLoading").classList.add("hidden");
        $("previewContent").classList.add("hidden");
        $("previewError").classList.remove("hidden");
        $("previewErrorText").textContent = payload.message || "Не вдалося отримати прев'ю.";
        break;

      case "preview_ready": {
        state.isLocalFile = Boolean(payload.is_local);
        state.localAudioOnly = Boolean(payload.local_audio_only);
        state.isGallery = Boolean(payload.is_gallery);
        state.isLive = Boolean(payload.is_live);
        state.hasVideoStream = Boolean(payload.has_video_stream);
        state.previewDuration = Number(payload.duration) || 0;
        state.clipRangeUserEdited = false;

        $("previewCard").classList.remove("hidden");
        $("previewLoading").classList.add("hidden");
        $("previewError").classList.add("hidden");
        $("previewContent").classList.remove("hidden");

        $("previewTitle").textContent = payload.title || "Без назви";
        $("previewTitle").title = payload.title || "";
        $("previewUploader").textContent = payload.uploader || "";
        $("previewDuration").textContent = `⏱ ${payload.duration_str || "—"}`;
        $("previewSize").textContent = `💾 ${payload.size_str || "—"}`;

        const kindBadge = $("previewKindBadge");
        if (state.isLocalFile) {
          kindBadge.textContent = state.localAudioOnly ? "Локальне аудіо" : "Локальне відео";
          kindBadge.classList.remove("hidden");
        } else if (state.isGallery) {
          kindBadge.textContent = "Фото / Галерея";
          kindBadge.classList.remove("hidden");
        } else if (payload.is_suno) {
          kindBadge.textContent = "Suno AI";
          kindBadge.classList.remove("hidden");
        } else {
          kindBadge.classList.add("hidden");
        }

        if (payload.thumb_data) {
          $("previewThumb").src = payload.thumb_data;
          $("previewThumb").classList.remove("hidden");
          $("previewThumbFallback").classList.add("hidden");
        } else {
          $("previewThumb").classList.add("hidden");
          $("previewThumbFallback").classList.remove("hidden");
          $("previewThumbFallback").textContent = state.isGallery ? "🖼" : (state.localAudioOnly || payload.is_suno ? "🎵" : "🎬");
        }

        $("saveCoverBtn").classList.toggle("hidden", !payload.has_cover);

        if (state.localAudioOnly) {
          setModeUI(state.options.mode_audio, false);
        }

        const clipBlocked = state.isGallery || state.isLive;
        $("clipCheckWrap").classList.toggle("hidden", state.isGallery);
        $("clipCheck").disabled = clipBlocked;
        $("previewClipBtn").disabled = clipBlocked;
        if (clipBlocked) {
          $("clipCheck").checked = false;
          $("clipSection").classList.add("hidden");
          $("clipSizeBadge").classList.add("hidden");
          timeline.setDuration(0, 0, null);
        } else if (state.previewDuration > 0) {
          const startHint = payload.timestamp_sec && payload.timestamp_sec > 0 && payload.timestamp_sec < state.previewDuration
            ? payload.timestamp_sec
            : 0;
          const defRange = computeDefaultClipRange(state.previewDuration, startHint);
          timeline.setDuration(state.previewDuration, defRange.start, defRange.end);
        } else {
          timeline.setDuration(0, 0, null);
        }
        timeline.setTiles([]);

        $("activeFrameImg").classList.add("hidden");
        $("activeFrameEmpty").classList.remove("hidden");
        $("activeFrameCaption").textContent = "Активний кадр";

        if ($("clipCheck").checked && state.previewDuration > 0 && state.hasVideoStream && !state.isGallery && !isAudioMode()) {
          timeline._requestActiveFrame("playhead", true);
        }

        updateDownloadButtonUI();
        scheduleSizeEstimate();
        break;
      }

      case "filmstrip":
        timeline.setTiles(payload.tiles || []);
        break;

      case "active_frame":
        $("activeFrameCaption").textContent = payload.caption || "Активний кадр";
        if (payload.image_data) {
          $("activeFrameImg").src = payload.image_data;
          $("activeFrameImg").classList.remove("hidden");
          $("activeFrameEmpty").classList.add("hidden");
        }
        break;

      case "ffplay_state": {
        state.isFfplayActive = Boolean(payload.playing);
        const btn = $("previewClipBtn");
        if (payload.playing && payload.loading) {
          $("previewClipBtnIcon").textContent = "⏳";
          $("previewClipBtnLabel").textContent = "Стоп";
          btn.classList.add("btn-danger");
          btn.classList.remove("btn-secondary");
        } else if (payload.playing) {
          $("previewClipBtnIcon").textContent = "⏹";
          $("previewClipBtnLabel").textContent = "Стоп";
          btn.classList.add("btn-danger");
          btn.classList.remove("btn-secondary");
        } else {
          $("previewClipBtnIcon").textContent = "▶";
          $("previewClipBtnLabel").textContent = "Перегляд";
          btn.classList.remove("btn-danger");
          btn.classList.add("btn-secondary");
        }
        break;
      }

      case "post_download": {
        const enabled = Boolean(payload.enabled && payload.filepath);
        const inCache = Boolean(enabled && payload.in_cache);
        state.lastDownloadedFile = enabled ? payload.filepath : "";
        state.lastDownloadedInCache = inCache;
        $("revealFileBtn").disabled = !enabled;
        $("copyFileBtn").disabled = !enabled;
        $("telegramBtn").disabled = !enabled;
        $("saveFromCacheBtn").classList.toggle("hidden", !inCache);
        break;
      }

      case "cache_stats":
        updateCacheStatsUI(payload);
        break;

      case "queue_updated":
        renderQueue(payload.items || []);
        break;

      case "history_updated":
        state.history = Array.isArray(payload.items) ? payload.items : [];
        if (!$("historyModal").classList.contains("hidden")) {
          renderHistoryModal();
        }
        break;

      case "config_updated":
        if (payload.config) applyConfigToUI(payload.config);
        break;

      case "native_host_status":
        renderNativeHostStatus(payload);
        break;

      case "update_available":
        state.updateInfo = payload;
        $("updateBadgeText").textContent = `v${payload.version_str || ""}`;
        $("updateBadgeBtn").classList.remove("hidden");
        break;

      case "update_check_result": {
        const box = $("aboutUpdateStatus");
        box.classList.remove("hidden");
        box.textContent = payload.message || "";
        $("aboutCheckUpdateBtn").disabled = false;
        if (payload.status === "available" && payload.info) {
          renderUpdateModal(payload.info);
          closeModal("aboutModal");
          openModal("updateModal");
        }
        break;
      }

      case "update_progress": {
        $("updateProgressWrap").classList.remove("hidden");
        const pct = Math.round(Math.max(0, Math.min(1, Number(payload.fraction) || 0)) * 100);
        $("updateProgressBar").style.width = `${pct}%`;
        $("updateProgressText").textContent = payload.text || "";
        if (payload.error) {
          $("updateErrorBox").textContent = payload.error;
          $("updateErrorBox").classList.remove("hidden");
          $("updateCancelBtn").classList.add("hidden");
          $("updateInstallBtn").classList.remove("hidden");
          $("updateInstallBtn").disabled = false;
          $("updateLaterBtn").classList.remove("hidden");
        }
        break;
      }

      case "reset_ui":
        if (payload.clear_url) {
          $("urlInput").value = "";
        }
        state.isLocalFile = false;
        state.localAudioOnly = false;
        state.isGallery = false;
        state.isLive = false;
        state.hasVideoStream = false;
        state.previewDuration = 0;
        state.clipRangeUserEdited = false;
        $("previewCard").classList.add("hidden");
        $("previewContent").classList.add("hidden");
        $("previewError").classList.add("hidden");
        $("clipCheckWrap").classList.remove("hidden");
        $("clipCheck").disabled = false;
        $("previewClipBtn").disabled = false;
        $("clipCheck").checked = false;
        $("clipSection").classList.add("hidden");
        $("progressBar").classList.remove("indeterminate");
        $("progressBar").style.width = "0%";
        $("progressStats").textContent = "";
        $("playlistCounter").classList.add("hidden");
        timeline.setDuration(0, 0, null);
        timeline.setTiles([]);
        updateClearUrlBtn();
        break;

      case "ipc_open_url":
      case "tray_paste_url":
      case "drop_source": {
        const src = String(payload.url || payload.path || "").trim();
        if (!src) break;
        if (payload.mode === "audio" || payload.mode === "mp3" || payload.mode === "m4a") {
          setModeUI(state.options.mode_audio, true);
          applyExternalAudioFormat(payload.mode);
        } else if (payload.mode === "video") {
          setModeUI(state.options.mode_video, true);
        }
        $("urlInput").value = src;
        updateClearUrlBtn();
        callApi("inspect_source", src, true);
        break;
      }

      default:
        break;
    }
  }

  // "m4a" / "mp3" з розширення визначають і якість аудіо, "audio" лишає збережену
  function applyExternalAudioFormat(fmt) {
    if (fmt !== "mp3" && fmt !== "m4a") return;
    const select = $("audioQualitySelect");
    const values = Array.from(select.options).map((o) => o.value);
    const isM4a = (v) => v.includes("M4A");
    if (fmt === "m4a" ? isM4a(select.value) : !isM4a(select.value)) return;
    const next = values.find((v) => (fmt === "m4a" ? isM4a(v) : !isM4a(v)));
    if (!next) return;
    select.value = next;
    saveConfigPatch({ audio_quality: next });
  }

  window.__yoinkEvent = handleBackendEvent;

  // ---------------------------------------------------------------------------
  // Smart Viewport-Constrained Tooltips for (?) buttons
  // ---------------------------------------------------------------------------
  function setupTooltips() {
    const tip = $("globalTooltip");
    let currentBtn = null;

    const show = (btn) => {
      const text = btn.dataset.tip;
      if (!text) return;
      currentBtn = btn;
      tip.textContent = text;
      tip.classList.remove("hidden");

      const rect = btn.getBoundingClientRect();
      const tipRect = tip.getBoundingClientRect();
      const margin = 10;

      let left = rect.left + rect.width / 2 - tipRect.width / 2;
      left = Math.max(margin, Math.min(window.innerWidth - tipRect.width - margin, left));

      let top = rect.top - tipRect.height - 8;
      if (top < margin) {
        top = rect.bottom + 8;
      }
      if (top + tipRect.height > window.innerHeight - margin) {
        top = window.innerHeight - tipRect.height - margin;
      }

      tip.style.left = `${Math.round(left)}px`;
      tip.style.top = `${Math.round(top)}px`;
    };

    const hide = () => {
      currentBtn = null;
      tip.classList.add("hidden");
    };

    document.querySelectorAll(".help-dot").forEach((btn) => {
      btn.addEventListener("mouseenter", () => show(btn));
      btn.addEventListener("focus", () => show(btn));
      btn.addEventListener("mouseleave", hide);
      btn.addEventListener("blur", hide);
    });

    window.addEventListener("scroll", () => { if (currentBtn) hide(); }, true);
  }

  // ---------------------------------------------------------------------------
  // Native-feeling Browser Lockdown + Drag & Drop Overlay
  // ---------------------------------------------------------------------------
  function setupDesktopBehavior() {
    // Disable browser context menu outside text inputs / logs
    document.addEventListener("contextmenu", (e) => {
      const allow = e.target.closest("input, textarea, .log-pane, .changelog-box, code");
      if (!allow) {
        e.preventDefault();
      }
    });

    // Block F5 / Ctrl+R / Ctrl+Shift+R reload; handle Esc & Enter for modals
    document.addEventListener("keydown", (e) => {
      if (e.key === "F5" || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "r")) {
        e.preventDefault();
        return;
      }
      if (e.key === "Escape") {
        if (closeTopModal()) {
          e.preventDefault();
        }
        return;
      }
      if (e.key === "Enter" && !$("confirmModal").classList.contains("hidden")) {
        e.preventDefault();
        $("confirmOkBtn").click();
      }
    });

    // Drag & Drop visual overlay + URL drop fallback (local files with full paths are handled by PyWebView DOM drop)
    const overlay = $("dropOverlay");
    const showOverlay = () => overlay.classList.remove("hidden");
    const hideOverlay = () => {
      state.dragDepth = 0;
      overlay.classList.add("hidden");
    };

    window.addEventListener("dragenter", (e) => {
      e.preventDefault();
      state.dragDepth += 1;
      showOverlay();
    });

    window.addEventListener("dragover", (e) => {
      e.preventDefault();
      if (e.dataTransfer) {
        e.dataTransfer.dropEffect = "copy";
      }
      showOverlay();
    });

    window.addEventListener("dragleave", (e) => {
      e.preventDefault();
      state.dragDepth = Math.max(0, state.dragDepth - 1);
      if (state.dragDepth === 0) {
        hideOverlay();
      }
    });

    window.addEventListener("drop", (e) => {
      e.preventDefault();
      hideOverlay();
      // If a URL / text was dragged from a browser, handle immediately
      const dt = e.dataTransfer;
      if (dt && (!dt.files || dt.files.length === 0)) {
        const droppedText = (dt.getData("text/uri-list") || dt.getData("text/plain") || "").trim();
        const firstLine = droppedText.split(/\r?\n/).find((ln) => ln.trim() && !ln.trim().startsWith("#"));
        if (firstLine) {
          $("urlInput").value = firstLine.trim();
          updateClearUrlBtn();
          callApi("inspect_source", firstLine.trim(), true);
        }
      }
    });
  }

  // ---------------------------------------------------------------------------
  // Bind UI Controls
  // ---------------------------------------------------------------------------
  function bindUI() {
    // Header buttons
    $("aboutBtn").addEventListener("click", () => {
      $("aboutUpdateStatus").classList.add("hidden");
      openModal("aboutModal");
    });

    $("updateBadgeBtn").addEventListener("click", () => {
      if (state.updateInfo) {
        renderUpdateModal(state.updateInfo);
        openModal("updateModal");
      }
    });

    $("pluginBtn").addEventListener("click", async () => {
      const st = await callApi("get_native_host_status");
      if (st) renderNativeHostStatus(st);
      openModal("pluginModal");
    });

    $("trayBtn").addEventListener("click", () => callApi("hide_to_tray"));

    $("resetBtn").addEventListener("click", async () => {
      const ok = await showConfirm(
        "Скинути стан?",
        "Очистити поточне посилання, прев'ю, кеш таймлайну та тимчасові файли?",
        "Скинути"
      );
      if (ok) {
        callApi("full_reset", true);
      }
    });

    $("historyBtn").addEventListener("click", async () => {
      const items = await callApi("get_history");
      if (Array.isArray(items)) state.history = items;
      renderHistoryModal();
      openModal("historyModal");
    });

    $("updateYtdlpBtn").addEventListener("click", () => callApi("update_ytdlp"));

    $("copyWingetBtn").addEventListener("click", () => {
      callApi("copy_text", state.wingetCmd);
    });
    $("recheckFfmpegBtn").addEventListener("click", () => callApi("recheck_ffmpeg"));

    // Source input
    $("urlInput").addEventListener("input", updateClearUrlBtn);
    $("urlInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        const val = $("urlInput").value.trim();
        if (val) callApi("inspect_source", val, true);
      }
    });
    $("urlInput").addEventListener("paste", () => {
      setTimeout(() => {
        updateClearUrlBtn();
        const val = $("urlInput").value.trim();
        if (val) callApi("inspect_source", val, false);
      }, 30);
    });

    $("clearUrlBtn").addEventListener("click", () => {
      $("urlInput").value = "";
      updateClearUrlBtn();
      callApi("full_reset", true);
      $("urlInput").focus();
    });

    $("pasteBtn").addEventListener("click", async () => {
      const res = await callApi("paste_clipboard");
      if (res && res.text) {
        $("urlInput").value = res.text;
        updateClearUrlBtn();
        callApi("inspect_source", res.text, true);
      }
    });

    $("pickFileBtn").addEventListener("click", async () => {
      const res = await callApi("pick_local_file");
      if (res && res.path) {
        $("urlInput").value = res.path;
        updateClearUrlBtn();
        callApi("inspect_source", res.path, true);
      }
    });

    $("inspectBtn").addEventListener("click", () => {
      const val = $("urlInput").value.trim();
      if (val) callApi("inspect_source", val, true);
    });

    $("saveCoverBtn").addEventListener("click", () => callApi("save_cover"));

    // Format & options
    document.querySelectorAll("#modeSegment .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => setModeUI(btn.dataset.mode, true));
    });

    $("qualitySelect").addEventListener("change", () => {
      syncQualitySliderFromSelect();
      saveConfigPatch({ quality: $("qualitySelect").value });
      scheduleSizeEstimate();
    });

    $("audioQualitySelect").addEventListener("change", () => {
      saveConfigPatch({ audio_quality: $("audioQualitySelect").value });
      scheduleSizeEstimate();
    });

    $("overwriteCheck").addEventListener("change", () => saveConfigPatch({ overwrite: $("overwriteCheck").checked }));
    $("playlistCheck").addEventListener("change", () => saveConfigPatch({ playlist: $("playlistCheck").checked }));
    $("muteCheck").addEventListener("change", () => {
      saveConfigPatch({ mute_audio: $("muteCheck").checked });
      scheduleSizeEstimate();
    });

    $("clipCheck").addEventListener("change", () => {
      if (state.isGallery || state.isLive) {
        $("clipCheck").checked = false;
        $("clipSection").classList.add("hidden");
        return;
      }
      const on = $("clipCheck").checked;
      $("clipSection").classList.toggle("hidden", !on);
      if (on) {
        updateTimelineModeUI();
        if (state.previewDuration > 0) {
          const curEnd = parseTimecode($("clipEndInput").value);
          if (!state.clipRangeUserEdited || curEnd === null || curEnd > state.previewDuration) {
            const defRange = computeDefaultClipRange(state.previewDuration, timeline.startSec);
            timeline.setDuration(state.previewDuration, defRange.start, defRange.end);
          } else {
            timeline.render();
          }
          scheduleSizeEstimate();
          if (state.hasVideoStream && !state.isGallery && !isAudioMode() && $("activeFrameImg").classList.contains("hidden")) {
            timeline._requestActiveFrame("playhead", true);
          }
        } else {
          if (!$("clipStartInput").value.trim()) {
            $("clipStartInput").value = "00:00:00.0";
          }
          updateClipDurationBadge();
        }
      }
    });

    $("advancedToggleBtn").addEventListener("click", () => {
      state.advancedOpen = !state.advancedOpen;
      $("advancedPanel").classList.toggle("collapsed", !state.advancedOpen);
      $("advancedToggleLabel").textContent = state.advancedOpen ? "Додатково ▴" : "Додатково ▾";
    });

    // Advanced switches
    $("soundFinishSwitch").addEventListener("change", () => saveConfigPatch({ sound_finish: $("soundFinishSwitch").checked }));
    $("autoCopySwitch").addEventListener("change", () => saveConfigPatch({ auto_copy_clipboard: $("autoCopySwitch").checked }));
    $("cleanNamesSwitch").addEventListener("change", () => saveConfigPatch({ clean_filenames: $("cleanNamesSwitch").checked }));
    $("sponsorblockSwitch").addEventListener("change", () => saveConfigPatch({ sponsorblock: $("sponsorblockSwitch").checked }));

    $("gpuAccelSwitch").addEventListener("change", () => {
      const enabled = $("gpuAccelSwitch").checked;
      saveConfigPatch({ gpu_accel: enabled });
      callApi("toggle_gpu", enabled);
    });

    $("fastCutSwitch").addEventListener("change", () => {
      updateCutModePill();
      saveConfigPatch({ fast_cut: $("fastCutSwitch").checked });
    });

    $("cutModeToggleBtn").addEventListener("click", () => {
      $("fastCutSwitch").checked = !$("fastCutSwitch").checked;
      updateCutModePill();
      saveConfigPatch({ fast_cut: $("fastCutSwitch").checked });
    });

    $("closeToTraySwitch").addEventListener("change", () => saveConfigPatch({ close_to_tray: $("closeToTraySwitch").checked }));
    $("cacheAutoCopySwitch").addEventListener("change", () => saveConfigPatch({ cache_auto_copy: $("cacheAutoCopySwitch").checked }));
    $("cacheTtlSelect").addEventListener("change", () => {
      const ttl = Number($("cacheTtlSelect").value);
      saveConfigPatch({ cache_ttl_hours: Number.isFinite(ttl) ? ttl : 24 });
    });

    // Cookies & selects
    $("cookiesSelect").addEventListener("change", () => {
      const browser = $("cookiesSelect").value;
      if (browser !== "Без cookies" && state.config.cookies_file) {
        setCookiesFileUI("");
        saveConfigPatch({ cookies_browser: browser, cookies_file: "" });
      } else {
        saveConfigPatch({ cookies_browser: browser });
      }
    });

    $("pickCookiesBtn").addEventListener("click", async () => {
      const res = await callApi("pick_cookies_file");
      if (res && res.path) {
        setCookiesFileUI(res.path);
        saveConfigPatch({ cookies_file: res.path, cookies_browser: "Без cookies" });
      }
    });

    $("clearCookiesFileBtn").addEventListener("click", () => {
      setCookiesFileUI("");
      saveConfigPatch({ cookies_file: "" });
    });

    $("templateSelect").addEventListener("change", () => saveConfigPatch({ filename_template: $("templateSelect").value }));
    $("speedSelect").addEventListener("change", () => saveConfigPatch({ speed_limit: $("speedSelect").value }));
    $("parallelSelect").addEventListener("change", () => saveConfigPatch({ parallel_downloads: $("parallelSelect").value }));

    $("resetSettingsBtn").addEventListener("click", async () => {
      const ok = await showConfirm(
        "Скинути налаштування?",
        "Повернути всі параметри програми (крім історії) до заводських значень?",
        "Скинути",
        true
      );
      if (ok) {
        await callApi("reset_settings");
      }
    });

    // Clip controls
    document.querySelectorAll("#clipOutputSegment .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => setClipOutputUI(btn.dataset.clipOut, true));
    });

    $("clipQualitySlider").addEventListener("input", () => {
      const steps = state.options.quality_steps || ["360p", "480p", "720p", "1080p", "Оригінал"];
      const idx = Math.max(0, Math.min(steps.length - 1, Number($("clipQualitySlider").value) || 0));
      const q = steps[idx];
      $("clipQualityLabel").textContent = q;
      $("qualitySelect").value = q;
      saveConfigPatch({ quality: q });
      scheduleSizeEstimate();
    });

    const syncManualTimecodes = () => {
      state.clipRangeUserEdited = true;
      const s = parseTimecode($("clipStartInput").value);
      const e = parseTimecode($("clipEndInput").value);
      if (s !== null && e !== null && e > s) {
        timeline.setRange(s, e);
        if (timeline.duration > 0) {
          syncTimecodeInputsFromTimeline();
        }
        scheduleSizeEstimate();
      } else {
        updateClipDurationBadge();
      }
    };
    $("clipStartInput").addEventListener("change", syncManualTimecodes);
    $("clipEndInput").addEventListener("change", syncManualTimecodes);

    $("previewClipBtn").addEventListener("click", () => {
      callApi(
        "toggle_preview",
        $("urlInput").value.trim(),
        $("clipStartInput").value.trim(),
        $("clipEndInput").value.trim(),
        isAudioMode(),
        $("muteCheck").checked
      );
    });

    // Output directory, cache toggle & post-download actions
    document.querySelectorAll("#saveTargetSegment .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const toCache = btn.dataset.saveTarget === "cache";
        setSaveTargetUI(toCache, true);
        if (toCache) {
          callApi("get_cache_stats").then((st) => {
            if (st) updateCacheStatsUI(st);
          });
        }
      });
    });
    $("clearCacheBtn").addEventListener("click", async () => {
      const res = await callApi("clear_cache");
      if (res && res.cache_stats) {
        updateCacheStatsUI(res.cache_stats);
      }
    });
    $("saveFromCacheBtn").addEventListener("click", async () => {
      const res = await callApi("save_cached_file_to_folder", state.lastDownloadedFile);
      if (res && res.cache_stats) {
        updateCacheStatsUI(res.cache_stats);
      }
    });
    $("outputDirInput").addEventListener("change", () => {
      if (!state.config.save_to_cache) {
        saveConfigPatch({ output_dir: $("outputDirInput").value.trim() });
      }
    });
    $("pickDirBtn").addEventListener("click", async () => {
      const res = await callApi("pick_output_dir");
      if (res && res.path) {
        $("outputDirInput").value = res.path;
        saveConfigPatch({ output_dir: res.path });
      }
    });
    $("openDirBtn").addEventListener("click", () => callApi("open_output_dir", $("outputDirInput").value.trim()));
    $("revealFileBtn").addEventListener("click", () => callApi("reveal_last_file", state.lastDownloadedFile));
    $("copyFileBtn").addEventListener("click", () => callApi("copy_last_file", state.lastDownloadedFile));
    $("telegramBtn").addEventListener("click", () => callApi("send_to_telegram", state.lastDownloadedFile));

    // Main Download / Cancel & Queue
    $("downloadBtn").addEventListener("click", async () => {
      if (state.isDownloading) {
        const ok = await showConfirm(
          "Скасувати завантаження?",
          "Зупинити поточний процес і видалити недокачані тимчасові файли?",
          "Скасувати процес",
          true
        );
        if (ok) callApi("cancel_download");
        return;
      }
      callApi("start_download", collectTaskPayload(), false);
    });

    $("addToQueueBtn").addEventListener("click", async () => {
      const res = await callApi("add_to_queue", collectTaskPayload());
      if (res && res.ok) {
        if (state.logCollapsed) {
          state.logCollapsed = false;
          applyBottomPanelCollapseUI();
          saveConfigPatch({ log_collapsed: false });
        }
        setBottomTab("queue");
      }
    });

    // Bottom panel tabs & toggle
    $("tabLogBtn").addEventListener("click", () => {
      setBottomTab("log");
      if (state.logCollapsed) {
        state.logCollapsed = false;
        applyBottomPanelCollapseUI();
        saveConfigPatch({ log_collapsed: false });
      }
    });
    $("tabQueueBtn").addEventListener("click", () => {
      setBottomTab("queue");
      if (state.logCollapsed) {
        state.logCollapsed = false;
        applyBottomPanelCollapseUI();
        saveConfigPatch({ log_collapsed: false });
      }
    });
    $("toggleBottomBtn").addEventListener("click", () => {
      state.logCollapsed = !state.logCollapsed;
      applyBottomPanelCollapseUI();
      saveConfigPatch({ log_collapsed: state.logCollapsed });
    });
    $("clearLogBtn").addEventListener("click", () => {
      $("logPane").innerHTML = "";
      state.logLinesCount = 0;
    });
    $("startQueueBtn").addEventListener("click", () => callApi("start_queue"));
    $("clearQueueBtn").addEventListener("click", () => callApi("clear_queue"));

    // Modals close buttons & backdrop clicks
    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
    });
    document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
      backdrop.addEventListener("mousedown", (e) => {
        if (e.target === backdrop) closeModal(backdrop.id);
      });
    });

    // Confirm modal actions
    const resolveConfirm = (val) => {
      const r = state.confirmResolver;
      state.confirmResolver = null;
      $("confirmModal").classList.add("hidden");
      if (r) r(val);
    };
    $("confirmOkBtn").addEventListener("click", () => resolveConfirm(true));
    $("confirmCancelBtn").addEventListener("click", () => resolveConfirm(false));
    $("confirmCloseX").addEventListener("click", () => resolveConfirm(false));

    // About modal actions
    $("aboutCheckUpdateBtn").addEventListener("click", () => {
      $("aboutCheckUpdateBtn").disabled = true;
      const box = $("aboutUpdateStatus");
      box.textContent = "Перевірка оновлень на GitHub...";
      box.classList.remove("hidden");
      callApi("check_updates");
    });
    $("aboutGithubBtn").addEventListener("click", () => callApi("open_external_url", state.githubRepoUrl));

    // Plugin modal actions
    $("copyChromeExtBtn").addEventListener("click", () => callApi("copy_text", "chrome://extensions"));
    $("copyOperaExtBtn").addEventListener("click", () => callApi("copy_text", "opera://extensions"));
    $("openExtDirBtn").addEventListener("click", () => callApi("open_extension_dir"));
    $("registerNativeHostBtn").addEventListener("click", () => {
      callApi("register_native_host", $("extraExtIdInput").value.trim());
    });

    // History modal actions
    $("clearHistoryBtn").addEventListener("click", async () => {
      const ok = await showConfirm(
        "Очистити історію?",
        "Видалити всі записи з історії завантажень (самі файли на диску залишаться)?",
        "Очистити",
        true
      );
      if (ok) {
        await callApi("clear_history");
        state.history = [];
        renderHistoryModal();
      }
    });

    // Update modal actions
    $("updateGithubBtn").addEventListener("click", () => {
      const url = (state.updateInfo && state.updateInfo.html_url) || state.githubRepoUrl;
      callApi("open_external_url", url);
    });
    $("updateInstallBtn").addEventListener("click", async () => {
      $("updateErrorBox").classList.add("hidden");
      $("updateInstallBtn").disabled = true;
      $("updateInstallBtn").classList.add("hidden");
      $("updateLaterBtn").classList.add("hidden");
      $("updateCancelBtn").classList.remove("hidden");
      $("updateProgressWrap").classList.remove("hidden");
      $("updateProgressBar").style.width = "0%";
      $("updateProgressText").textContent = "Завантаження оновлення...";
      const res = await callApi("install_update");
      if (res && res.opened_browser) {
        closeModal("updateModal");
      }
    });
    $("updateCancelBtn").addEventListener("click", () => {
      callApi("cancel_update");
      $("updateCancelBtn").classList.add("hidden");
      $("updateInstallBtn").classList.remove("hidden");
      $("updateInstallBtn").disabled = false;
      $("updateLaterBtn").classList.remove("hidden");
    });
  }

  // ---------------------------------------------------------------------------
  // Bootstrap
  // ---------------------------------------------------------------------------
  let booted = false;

  async function bootstrap() {
    if (booted) return;
    booted = true;

    setupTooltips();
    setupDesktopBehavior();
    bindUI();

    const init = await callApi("get_initial_state");
    if (init) {
      state.appVersion = init.app_version || "10.0";
      state.githubRepoUrl = init.github_repo_url || state.githubRepoUrl;
      state.wingetCmd = init.winget_ffmpeg_cmd || state.wingetCmd;
      state.isFrozen = Boolean(init.is_frozen);
      if (init.options) state.options = { ...state.options, ...init.options };

      $("versionBadge").textContent = `ver. ${state.appVersion}`;
      $("aboutVersionLine").textContent = `Версія ${state.appVersion} · Edge WebView2`;
      $("wingetCmdText").textContent = state.wingetCmd;

      if (init.config) applyConfigToUI(init.config);
      if (Array.isArray(init.history)) state.history = init.history;
      if (Array.isArray(init.queue)) renderQueue(init.queue);
      if (init.ffmpeg) handleBackendEvent("ffmpeg_status", init.ffmpeg);
      if (init.native_host) renderNativeHostStatus(init.native_host);
      if (init.update_info) handleBackendEvent("update_available", init.update_info);
      if (init.cache_stats) updateCacheStatsUI(init.cache_stats);
      if (init.last_downloaded_file) {
        handleBackendEvent("post_download", {
          enabled: true,
          filepath: init.last_downloaded_file,
          in_cache: Boolean(init.last_downloaded_in_cache),
        });
      }
    }

    updateDownloadButtonUI();
    await callApi("ui_ready");
  }

  window.addEventListener("pywebviewready", bootstrap);
  document.addEventListener("DOMContentLoaded", () => {
    if (getApi()) {
      bootstrap();
    }
  });
})();
