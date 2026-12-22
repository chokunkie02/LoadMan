// ทุกหน้า: จับ Alt ตอนคลิก (ให้เบราว์เซอร์โหลดเอง) และส่งลิงก์ magnet ไปที่ LoadMan
(() => {
  const altClick = (e) => {
    if (e.altKey) chrome.runtime.sendMessage({ alt: true }).catch(() => {});
  };
  document.addEventListener("mousedown", altClick, true);
  document.addEventListener("click", altClick, true);

  document.addEventListener("click", (e) => {
    if (e.altKey || e.button !== 0) return;
    const a = e.target.closest && e.target.closest('a[href^="magnet:"]');
    if (!a) return;
    e.preventDefault();
    e.stopPropagation();
    const href = a.href;
    chrome.runtime.sendMessage({ magnet: href }).then((r) => {
      if (!r || !r.ok) location.href = href; // แอปปิดอยู่: ให้โปรแกรมเดิมของเครื่องเปิดแทน
    }).catch(() => { location.href = href; });
  }, true);
})();
