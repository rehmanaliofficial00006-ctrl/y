// Direct video file par "Download" button. Streaming (blob/HLS) aur DRM video par nahi.
(() => {
  let button, video, timer;

  const eligible = (v) =>
    /^https?:\/\//i.test(v.currentSrc) && !v.mediaKeys && !/\.(m3u8|mpd)(\?|$)/i.test(v.currentSrc);

  function hideSoon() {
    clearTimeout(timer);
    timer = setTimeout(() => button && button.remove(), 2500);
  }

  document.addEventListener("mousemove", (e) => {
    const found = [...document.querySelectorAll("video")].find((v) => {
      const r = v.getBoundingClientRect();
      return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
    });
    if (!found || !eligible(found)) return;
    video = found;
    if (!button) {
      button = document.createElement("button");
      button.style.cssText =
        "position:fixed;z-index:2147483647;padding:6px 10px;background:#1769e0;color:#fff;" +
        "border:0;border-radius:4px;font:13px sans-serif;cursor:pointer";
      button.addEventListener("click", (event) => {
        if (!event.isTrusted) return;
        chrome.runtime.sendMessage({ type: "send", url: video.currentSrc }, (ok) => {
          button.textContent = ok ? "App ko bhej diya" : "Pehle app kholein";
        });
      });
    }
    if (!button.isConnected) {
      button.textContent = "⬇ Download video";
      document.documentElement.appendChild(button);
    }
    const r = video.getBoundingClientRect();
    button.style.top = Math.max(0, r.top + 8) + "px";
    button.style.left = Math.max(0, r.right - 160) + "px";
    hideSoon();
  }, { passive: true });
})();
