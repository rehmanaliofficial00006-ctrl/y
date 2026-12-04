const box = document.getElementById("enabled");
const status = document.getElementById("status");

chrome.storage.local.get("enabled").then(({ enabled = true }) => (box.checked = enabled));
box.addEventListener("change", () => chrome.storage.local.set({ enabled: box.checked }));

fetch("http://127.0.0.1:47653/ping", { headers: { "X-MyDownloader": "1" } })
  .then((res) => (status.textContent = res.ok ? "App chal rahi hai ✅" : "App ne mana kiya"))
  .catch(() => (status.textContent = "App band hai ❌"));
chrome.action.setBadgeText({ text: "" });
