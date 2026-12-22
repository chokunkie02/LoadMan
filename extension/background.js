// LoadMan extension: ดักการดาวน์โหลดตามนามสกุล ส่งไปให้แอป ถ้าแอปปิดอยู่ปล่อยให้เบราว์เซอร์โหลดเอง
const API = "http://127.0.0.1:47821";
let altUntil = 0;

async function call(path, body, ms = 1500) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), ms);
  try {
    const r = await fetch(API + path, {
      method: body ? "POST" : "GET",
      headers: { "X-LoadMan": "1", "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
      signal: ctl.signal,
    });
    return r.ok ? await r.json() : null;
  } catch (e) {
    return null;
  } finally {
    clearTimeout(t);
  }
}

function extOf(name) {
  const base = (name || "").split(/[\\/]/).pop().split("?")[0];
  const i = base.lastIndexOf(".");
  return i > 0 ? base.slice(i + 1).toLowerCase() : "";
}

async function cookiesFor(url) {
  try {
    const list = await chrome.cookies.getAll({ url });
    return list.map((c) => `${c.name}=${c.value}`).join("; ");
  } catch (e) {
    return "";
  }
}

chrome.downloads.onDeterminingFilename.addListener((item, suggest) => {
  (async () => {
    const url = item.finalUrl || item.url;
    if (!/^https?:/i.test(url) || Date.now() < altUntil) return false;
    const ext = extOf(item.filename) || extOf(new URL(url).pathname);
    const ping = await call("/ping", null, 800);
    if (!ping || !ping.intercept || !ping.exts.includes(ext)) return false;
    const sent = await call("/download", {
      url,
      filename: (item.filename || "").split(/[\\/]/).pop(),
      referrer: item.referrer || "",
      cookies: await cookiesFor(url),
      userAgent: navigator.userAgent,
      size: item.fileSize || item.totalBytes || -1,
    });
    return !!(sent && sent.ok);
  })().then((taken) => {
    if (taken) {
      chrome.downloads.cancel(item.id, () => {
        void chrome.runtime.lastError;
        chrome.downloads.erase({ id: item.id }, () => void chrome.runtime.lastError);
      });
    }
    try { suggest(); } catch (e) { /* ยกเลิกไปแล้ว */ }
  });
  return true; // ตอบแบบ async
});

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg.alt) {
    altUntil = Date.now() + 2000;
    return false;
  }
  if (msg.magnet) {
    call("/download", { url: msg.magnet }).then((r) => reply({ ok: !!(r && r.ok) }));
    return true;
  }
  if (msg.video) {
    call("/video", { url: msg.video }).then((r) => reply({ ok: !!(r && r.ok) }));
    return true;
  }
  return false;
});

function badge(tab, ok) {
  if (!tab || tab.id === undefined) return;
  chrome.action.setBadgeBackgroundColor({ color: ok ? "#1F8A65" : "#C0392B", tabId: tab.id });
  chrome.action.setBadgeText({ text: ok ? "✓" : "!", tabId: tab.id });
  chrome.action.setTitle({ title: ok ? "ส่งไปที่ LoadMan แล้ว" : "เปิด LoadMan ก่อน", tabId: tab.id });
  setTimeout(() => chrome.action.setBadgeText({ text: "", tabId: tab.id }), 2500);
}

// คลิกไอคอน extension = โหลดวิดีโอในแท็บนี้
chrome.action.onClicked.addListener(async (tab) => {
  if (!tab.url || !/^https?:/i.test(tab.url)) return;
  badge(tab, !!(await call("/video", { url: tab.url })));
});

// เมนูคลิกขวา
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({ id: "lm-link", title: "โหลดด้วย LoadMan", contexts: ["link"] });
    chrome.contextMenus.create({ id: "lm-media", title: "โหลดไฟล์นี้ด้วย LoadMan",
                                 contexts: ["video", "audio", "image"] });
    chrome.contextMenus.create({ id: "lm-page", title: "โหลดวิดีโอในหน้านี้ด้วย LoadMan",
                                 contexts: ["page"] });
  });
});

async function onMenu(info, tab) {
  const page = info.pageUrl || (tab && tab.url) || "";
  let url = info.menuItemId === "lm-link" ? info.linkUrl : info.srcUrl;
  let r = null;
  if (info.menuItemId === "lm-page" || (url && /^blob:/i.test(url))) {
    // วิดีโอแบบ blob: (Instagram, TikTok ฯลฯ) โหลดตรงไม่ได้ ให้ yt-dlp อ่านจากหน้าเว็บแทน
    r = await call("/video", { url: page });
  } else if (url && /^(https?|magnet):/i.test(url)) {
    r = await call("/download", {
      url,
      referrer: page,
      cookies: /^http/i.test(url) ? await cookiesFor(url) : "",
      userAgent: navigator.userAgent,
      filename: "",
    });
  }
  badge(tab, !!r);
  return r;
}
chrome.contextMenus.onClicked.addListener(onMenu);
