// YoinkDL v8.2 — Модуль визначення точного URL активного ролика у стрічці TikTok (tiktok.com/)
// Працює як всередині chrome.scripting.executeScript на живій сторінці, так і в автотестах DOM.

function isGenericTikTokFeedUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== "string") return false;
  try {
    const u = new URL(rawUrl);
    const host = u.hostname.toLowerCase();
    if (host !== "tiktok.com" && !host.endsWith(".tiktok.com")) return false;
    if (host === "vm.tiktok.com" || host === "vt.tiktok.com") return false;
    const p = u.pathname || "/";
    if (/\/(?:@[^/?#]+\/)?(?:video|photo|v)\/\d{15,22}/.test(p)) return false;
    if (/^\/t\/[A-Za-z0-9_-]+/.test(p)) return false;
    return true;
  } catch (_) {
    return false;
  }
}

/**
 * Самодостатня функція, яка виконується прямо в контексті вкладки TikTok (або тестового DOM).
 * Не залежить від зовнішніх змінних, щоб chrome.scripting.executeScript({ func }) серіалізував її без помилок.
 */
function extractActiveTikTokItemFromPage(docArg, winArg) {
  const doc = docArg || (typeof document !== "undefined" ? document : null);
  const win = winArg || (typeof window !== "undefined" ? window : null);
  if (!doc || !win) return { found: false, url: "" };

  function buildCanonicalTikTokUrl(authorRaw, kindRaw, itemId) {
    const cleanKind = String(kindRaw || "video").toLowerCase() === "photo" ? "photo" : "video";
    const cleanAuth = String(authorRaw || "").trim().replace(/^@+/, "");
    // НІКОЛИ не повертаємо /video/<id> без /@.../, бо TikTok редиректить на /404;
    // якщо автора в картці не знайдено — підставляємо валідний фолбек /@_/.
    const handle = /^[A-Za-z0-9_.-]{1,64}$/.test(cleanAuth) ? cleanAuth : "_";
    return `https://www.tiktok.com/@${handle}/${cleanKind}/${itemId}`;
  }

  const locHref = String((win.location && win.location.href) || "");
  const directWithUser = locHref.match(
    /^https?:\/\/(?:www\.|m\.)?tiktok\.com\/@([A-Za-z0-9_.-]+)\/(video|photo)\/(\d{15,22})/i
  );
  if (directWithUser) {
    return {
      found: true,
      url: buildCanonicalTikTokUrl(directWithUser[1], directWithUser[2], directWithUser[3]),
      source: "location"
    };
  }
  const directNoUser = locHref.match(
    /^https?:\/\/(?:www\.|m\.)?tiktok\.com\/(video|photo)\/(\d{15,22})/i
  );
  if (directNoUser) {
    return {
      found: true,
      url: buildCanonicalTikTokUrl("_", directNoUser[1], directNoUser[2]),
      source: "location"
    };
  }

  const vh = Number(win.innerHeight) || 800;
  const vw = Number(win.innerWidth) || 1200;
  const centerY = vh / 2;
  const centerX = vw / 2;

  function extractIdFromAttrString(str) {
    if (!str || typeof str !== "string") return "";
    const mXg = str.match(/(?:xgwrapper|one-column-item|grid-item-container|media-card)[-_](?:\d+[-_])?(\d{15,22})/i);
    if (mXg) return mXg[1];
    const mExact = str.match(/(?:^|[^0-9])(\d{18,20})(?:$|[^0-9])/);
    return mExact ? mExact[1] : "";
  }

  function countDistinctCardIds(container) {
    if (!container || !container.querySelectorAll) return 0;
    const ids = new Set();
    const articles = container.querySelectorAll(
      'article, [data-e2e="recommend-list-item-container"], [data-e2e="feed-item"], [data-scroll-index]'
    );
    if (articles.length >= 2) return articles.length;
    const wrappers = container.querySelectorAll('[id*="xgwrapper-"], a[href*="/video/"], a[href*="/photo/"]');
    for (let i = 0; i < wrappers.length && ids.size < 3; i++) {
      const el = wrappers[i];
      const idPart = extractIdFromAttrString(el.id || "") || extractIdFromAttrString(el.getAttribute("href") || "");
      if (idPart) ids.add(idPart);
    }
    return ids.size;
  }

  function findIsolatedCardRoot(startNode) {
    let cur = startNode;
    let bestRoot = startNode;
    let depth = 0;
    while (cur && cur !== doc.body && cur !== doc.documentElement && depth < 14) {
      bestRoot = cur;
      const tag = (cur.tagName || "").toUpperCase();
      const e2e = cur.getAttribute ? (cur.getAttribute("data-e2e") || "") : "";
      if (
        tag === "ARTICLE" ||
        e2e === "recommend-list-item-container" ||
        e2e === "feed-item" ||
        e2e === "user-post-item" ||
        e2e === "detail-video" ||
        (cur.hasAttribute && cur.hasAttribute("data-scroll-index"))
      ) {
        return cur;
      }
      const parent = cur.parentElement;
      if (!parent || parent === doc.body || parent === doc.documentElement) break;
      if (countDistinctCardIds(parent) >= 2) {
        return cur;
      }
      cur = parent;
      depth++;
    }
    return bestRoot;
  }

  function inspectReactPropsOnNode(node) {
    if (!node || typeof node !== "object") return null;
    let keys;
    try {
      keys = Object.keys(node);
    } catch (_) {
      return null;
    }
    for (const k of keys) {
      if (!k.startsWith("__reactFiber$") && !k.startsWith("__reactProps$")) continue;
      const rootObj = node[k];
      const visited = new Set();

      function walk(obj, d) {
        if (!obj || typeof obj !== "object" || d > 6 || visited.has(obj)) return null;
        visited.add(obj);

        const candId = String(obj.id || obj.aweme_id || obj.itemId || obj.videoId || "");
        if (/^\d{15,22}$/.test(candId)) {
          let auth = "";
          if (obj.author && typeof obj.author === "object") {
            auth = String(obj.author.uniqueId || obj.author.unique_id || "");
          } else if (typeof obj.authorUniqueId === "string") {
            auth = obj.authorUniqueId;
          }
          const isPhoto = Boolean(obj.imagePost || obj.aweme_type === 150);
          return { id: candId, author: auth, kind: isPhoto ? "photo" : "video" };
        }

        for (const propName of ["memoizedProps", "pendingProps", "item", "itemStruct", "videoData", "data", "return"]) {
          if (obj[propName] && typeof obj[propName] === "object") {
            const sub = walk(obj[propName], d + 1);
            if (sub) return sub;
          }
        }
        return null;
      }

      const res = walk(rootObj, 0);
      if (res) return res;
    }
    return null;
  }

  function parseCardForTikTokInfo(cardRoot, focusEl) {
    let videoId = "";
    let mediaKind = "video";
    let author = "";

    // 1. Прямі посилання <a href*="/video/"> або <a href*="/photo/"> всередині картки
    if (cardRoot && cardRoot.querySelectorAll) {
      const links = cardRoot.querySelectorAll('a[href*="/video/"], a[href*="/photo/"]');
      for (const a of links) {
        const href = a.getAttribute("href") || a.href || "";
        const mFull = href.match(/\/@([A-Za-z0-9_.-]+)\/(video|photo)\/(\d{15,22})/i);
        if (mFull) {
          return { author: mFull[1], kind: mFull[2].toLowerCase(), id: mFull[3], source: "card-link" };
        }
        const mShort = href.match(/\/(video|photo)\/(\d{15,22})/i);
        if (mShort && !videoId) {
          mediaKind = mShort[1].toLowerCase();
          videoId = mShort[2];
        }
      }
    }

    // 2. Перевірка ID контейнерів (xgwrapper-0-<id>, data-video-id, data-item-id) від focusEl до cardRoot і всередині cardRoot
    let walkEl = focusEl;
    let steps = 0;
    while (walkEl && steps < 12) {
      const candidates = [
        walkEl.id || "",
        walkEl.getAttribute ? (walkEl.getAttribute("data-video-id") || "") : "",
        walkEl.getAttribute ? (walkEl.getAttribute("data-item-id") || "") : "",
        walkEl.getAttribute ? (walkEl.getAttribute("data-xgplayerid") || "") : ""
      ];
      for (const c of candidates) {
        const extracted = extractIdFromAttrString(c);
        if (extracted) {
          videoId = extracted;
          break;
        }
      }
      if (videoId || walkEl === cardRoot) break;
      walkEl = walkEl.parentElement;
      steps++;
    }

    if (!videoId && cardRoot && cardRoot.querySelectorAll) {
      const idNodes = cardRoot.querySelectorAll('[id*="xgwrapper-"], [id*="item-"], [data-video-id], [data-item-id]');
      for (const n of idNodes) {
        const extracted =
          extractIdFromAttrString(n.id || "") ||
          extractIdFromAttrString(n.getAttribute("data-video-id") || "") ||
          extractIdFromAttrString(n.getAttribute("data-item-id") || "");
        if (extracted) {
          videoId = extracted;
          break;
        }
      }
    }

    // Визначаємо, чи це фото-карусель (photo mode)
    if (cardRoot && cardRoot.querySelector) {
      if (cardRoot.querySelector('[data-e2e*="photo"], [class*="PhotoMode"], [class*="swiper"]')) {
        if (!cardRoot.querySelector("video")) {
          mediaKind = "photo";
        }
      }
    }

    // 3. Витягуємо @author всередині ізольованої картки
    if (cardRoot && cardRoot.querySelectorAll) {
      const authorEl = cardRoot.querySelector(
        '[data-e2e="video-author-uniqueid"], [data-e2e="browse-username"], [data-e2e="feed-video-nickname"], [data-e2e="search-card-user-unique-id"]'
      );
      if (authorEl && authorEl.textContent) {
        const txt = authorEl.textContent.trim().replace(/^@+/, "");
        if (/^[A-Za-z0-9_.-]{1,64}$/.test(txt)) {
          author = txt;
        }
      }

      if (!author) {
        const userLinks = cardRoot.querySelectorAll('a[href*="/@"]');
        for (const ua of userLinks) {
          const href = ua.getAttribute("href") || ua.href || "";
          const mUser = href.match(/\/@([A-Za-z0-9_.-]{1,64})(?:[/?#]|$)/);
          if (mUser) {
            author = mUser[1];
            break;
          }
        }
      }
    }

    // 4. Перевірка React Fiber / Props (якщо ID або автор ще не знайдені в атрибутах)
    if (!videoId || !author) {
      let rNode = focusEl || cardRoot;
      let rSteps = 0;
      while (rNode && rSteps < 10) {
        const rInfo = inspectReactPropsOnNode(rNode);
        if (rInfo) {
          if (!videoId && rInfo.id) {
            videoId = rInfo.id;
            mediaKind = rInfo.kind || mediaKind;
          }
          if (!author && rInfo.author) {
            author = rInfo.author.replace(/^@+/, "");
          }
          if (videoId && author) break;
        }
        if (rNode === cardRoot) break;
        rNode = rNode.parentElement;
        rSteps++;
      }
    }

    if (videoId) {
      return { author, kind: mediaKind, id: videoId, source: "dom-card" };
    }
    return null;
  }

  // Збираємо кандидатів: спершу видимі <video>, потім картки стрічки (для фото-постів або паузи)
  const candidates = [];
  const videos = Array.from(doc.querySelectorAll("video"));
  for (const v of videos) {
    if (!v.getBoundingClientRect) continue;
    const rect = v.getBoundingClientRect();
    if (rect.height < 60 || rect.width < 50) continue;
    if (rect.bottom < 20 || rect.top > vh - 20) continue;

    const vCenterY = rect.top + rect.height / 2;
    const vCenterX = rect.left + rect.width / 2;
    const isPlaying = !v.paused && !v.ended && Number(v.readyState || 0) >= 2;
    const score =
      (isPlaying ? 10000 : 0) -
      Math.abs(vCenterY - centerY) * 4 -
      Math.abs(vCenterX - centerX) +
      Math.min(500, (rect.width * rect.height) / 1000);
    candidates.push({ el: v, score });
  }

  const cardContainers = Array.from(
    doc.querySelectorAll(
      '[data-e2e="recommend-list-item-container"], [data-e2e="feed-item"], article[data-scroll-index], article, [id^="xgwrapper-"]'
    )
  );
  for (const c of cardContainers) {
    if (!c.getBoundingClientRect) continue;
    const rect = c.getBoundingClientRect();
    if (rect.height < 100 || rect.width < 80) continue;
    if (rect.bottom < 40 || rect.top > vh - 40) continue;
    const cCenterY = rect.top + rect.height / 2;
    const score = 100 - Math.abs(cCenterY - centerY) * 4;
    candidates.push({ el: c, score });
  }

  candidates.sort((a, b) => b.score - a.score);

  for (const cand of candidates) {
    const cardRoot = findIsolatedCardRoot(cand.el);
    const info = parseCardForTikTokInfo(cardRoot, cand.el);
    if (info && info.id) {
      const cleanAuth = (info.author || "").trim().replace(/^@+/, "");
      const kind = info.kind === "photo" ? "photo" : "video";
      const builtUrl = buildCanonicalTikTokUrl(cleanAuth, kind, info.id);
      return {
        found: true,
        url: builtUrl,
        id: info.id,
        author: cleanAuth || "_",
        source: info.source
      };
    }
  }

  // Резерв: canonical / og:url, якщо там є точний /video/<id> або /photo/<id>
  for (const sel of ['link[rel="canonical"]', 'meta[property="og:url"]']) {
    const tag = doc.querySelector(sel);
    const val = tag ? (tag.getAttribute("href") || tag.getAttribute("content") || "") : "";
    const mCanUser = val.match(
      /^https?:\/\/(?:www\.|m\.)?tiktok\.com\/@([A-Za-z0-9_.-]+)\/(video|photo)\/(\d{15,22})/i
    );
    if (mCanUser) {
      return {
        found: true,
        url: buildCanonicalTikTokUrl(mCanUser[1], mCanUser[2], mCanUser[3]),
        source: "canonical"
      };
    }
    const mCanShort = val.match(
      /^https?:\/\/(?:www\.|m\.)?tiktok\.com\/(video|photo)\/(\d{15,22})/i
    );
    if (mCanShort) {
      return {
        found: true,
        url: buildCanonicalTikTokUrl("_", mCanShort[1], mCanShort[2]),
        source: "canonical"
      };
    }
  }

  return { found: false, url: "" };
}

if (typeof globalThis !== "undefined") {
  globalThis.YoinkTikTokDetector = {
    isGenericTikTokFeedUrl,
    extractActiveTikTokItemFromPage
  };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    isGenericTikTokFeedUrl,
    extractActiveTikTokItemFromPage
  };
}
