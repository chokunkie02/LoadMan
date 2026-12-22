// ปุ่มลอย "โหลดวิดีโอนี้" มุมขวาบนของวิดีโอ YouTube
(() => {
  const ID = "loadman-float";

  function isVideoPage() {
    return /^\/(watch|shorts\/)/.test(location.pathname);
  }

  function place() {
    const old = document.getElementById(ID);
    const player = document.querySelector("#movie_player, ytd-reel-video-renderer[is-active] #player-container");
    if (!isVideoPage() || !player) {
      if (old) old.remove();
      return;
    }
    if (old && old.parentElement === player) return;
    if (old) old.remove();
    const b = document.createElement("button");
    b.id = ID;
    b.type = "button";
    b.innerHTML = '<span class="lm-arrow">⬇</span><span class="lm-text">โหลดวิดีโอนี้</span>';
    b.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      b.classList.add("lm-busy");
      chrome.runtime.sendMessage({ video: location.href }).then((r) => {
        b.classList.remove("lm-busy");
        b.querySelector(".lm-text").textContent = r && r.ok ? "ส่งไปที่ LoadMan แล้ว" : "เปิด LoadMan ก่อน";
        setTimeout(() => (b.querySelector(".lm-text").textContent = "โหลดวิดีโอนี้"), 2500);
      }).catch(() => b.classList.remove("lm-busy"));
    });
    player.appendChild(b);
  }

  document.addEventListener("yt-navigate-finish", () => setTimeout(place, 300));
  setInterval(place, 1500);
  place();
})();
