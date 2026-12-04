const APP = "http://127.0.0.1:47653";
const HEADERS = { "X-MyDownloader": "1" };
const TYPES = /\.(zip|rar|7z|tar|gz|exe|msi|apk|dmg|deb|iso|pdf|docx?|xlsx?|pptx?|mp4|mkv|avi|mov|webm|mp3|wav|flac|m4a|ogg)$/i;
const isWeb = (url) => /^https?:\/\//i.test(url || "");

async function send(url, referer) {
  try {
    const res = await fetch(APP + "/add", {
      method: "POST",
      headers: HEADERS,
      body: JSON.stringify({ url, referer }),
      signal: AbortSignal.timeout(2000),
    });
    return res.ok;
  } catch {
    return false;
  }
}

async function sendOrWarn(url, referer) {
  const ok = await send(url, referer);
  chrome.action.setBadgeText({ text: ok ? "" : "!" });
  return ok;
}

chrome.downloads.onDeterminingFilename.addListener((item, suggest) => {
  (async () => {
    const url = item.finalUrl || item.url;
    const { enabled = true } = await chrome.storage.local.get("enabled");
    if (enabled && !item.incognito && !item.byExtensionId && isWeb(url) && TYPES.test(item.filename)) {
      // Browser ka download tabhi rokein jab app ne link le liya ho.
      if (await sendOrWarn(url, item.referrer)) {
        await chrome.downloads.cancel(item.id).catch(() => {});
        await chrome.downloads.erase({ id: item.id });
      }
    }
  })().catch(console.error).finally(() => suggest());
  return true;
});

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "send",
    title: "MyDownloader se download karo",
    contexts: ["link", "video", "audio", "image"],
  });
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  const url = info.srcUrl && isWeb(info.srcUrl) ? info.srcUrl : info.linkUrl;
  if (isWeb(url)) sendOrWarn(url, info.pageUrl || tab?.url);
});

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg.type === "send" && isWeb(msg.url)) {
    sendOrWarn(msg.url, sender.url).then(reply);
    return true;
  }
});
