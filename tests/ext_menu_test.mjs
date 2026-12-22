// เทสต์เมนูคลิกขวาของ extension ผ่าน CDP (โปรไฟล์ชั่วคราว ไม่แตะโปรไฟล์ของผู้ใช้)
// ใช้: node tests/ext_menu_test.mjs <browser.exe> <extension dir> <file url> <page url>
// ต้องเปิดแอป (ตัวที่จะเทสต์) ไว้ที่พอร์ต 47821 ก่อน
import { spawn, execSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [exe, ext, fileUrl, pageUrl] = process.argv.slice(2);
const prof = mkdtempSync(join(tmpdir(), "lm-menu-"));
const PORT = 9333;
const b = spawn(exe, [`--user-data-dir=${prof}`, `--load-extension=${ext}`,
  `--disable-extensions-except=${ext}`, "--disable-features=DisableLoadExtensionCommandLineSwitch",
  `--remote-debugging-port=${PORT}`, "--no-first-run", "--no-default-browser-check", "about:blank"]);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function swTarget() {
  for (let i = 0; i < 40; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
      const t = list.find((x) => x.type === "service_worker" && x.url.startsWith("chrome-extension://ckehkjamcgpgplidlflampmapcaghcio/"));
      if (t) return t;
    } catch {}
    await sleep(250);
  }
  throw new Error("ไม่เจอ service worker ของ extension");
}

let ok = true;
try {
  const t = await swTarget();
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 0;
  const pending = new Map();
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); }
  };
  const ev = (expr) => new Promise((r) => {
    const i = ++id;
    pending.set(i, r);
    ws.send(JSON.stringify({ id: i, method: "Runtime.evaluate",
      params: { expression: expr, awaitPromise: true, returnByValue: true } }));
  }).then((d) => d.result?.result?.value ?? d.result?.exceptionDetails?.exception?.description);

  await sleep(800);  // ให้ onInstalled สร้างเมนูเสร็จ
  const menus = await ev(`Promise.all(["lm-link","lm-media","lm-page"].map(id => new Promise(r =>
      chrome.contextMenus.update(id, {}, () => r(id + ":" + (chrome.runtime.lastError ? "ไม่มี" : "มี"))))))`);
  console.log("เมนู:", menus);
  if (!Array.isArray(menus) || menus.some((m) => m.endsWith("ไม่มี"))) ok = false;

  const link = await ev(`onMenu({menuItemId:"lm-link", linkUrl:${JSON.stringify(fileUrl)},
      pageUrl:${JSON.stringify(pageUrl)}}, {id: 1}).then(r => JSON.stringify(r))`);
  console.log("คลิกขวาที่ลิงก์ไฟล์ →", link);
  const blob = await ev(`onMenu({menuItemId:"lm-media", srcUrl:"blob:https://www.instagram.com/abc",
      pageUrl:${JSON.stringify(pageUrl)}}, {id: 1}).then(r => JSON.stringify(r))`);
  console.log("คลิกขวาที่วิดีโอ blob →", blob);
  if (!link || link === "null" || !blob || blob === "null") ok = false;
  ws.close();
} catch (e) {
  console.log("ผิดพลาด:", e.message);
  ok = false;
}
try { execSync(`taskkill /F /T /PID ${b.pid}`, { stdio: "ignore" }); } catch {}
await sleep(1000);
rmSync(prof, { recursive: true, force: true });
console.log(ok ? "ผ่าน" : "ไม่ผ่าน");
process.exit(ok ? 0 : 1);
