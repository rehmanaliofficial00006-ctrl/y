"""Queue, speed limit, categories, scheduler aur checksum."""
import datetime
import hashlib
import json
import os
import re
import threading
import time

CATEGORIES = {
    "Video": "mp4 mkv avi mov webm",
    "Music": "mp3 wav flac m4a ogg",
    "Images": "jpg jpeg png gif webp",
    "Documents": "pdf doc docx xls xlsx ppt pptx txt",
    "Compressed": "zip rar 7z tar gz",
    "Programs": "exe msi apk dmg deb iso",
}


def category(name):
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    return next((c for c, exts in CATEGORIES.items() if ext in exts.split()), "Other")


def extract_links(text):
    """Text se http/https links, bina duplicate ke."""
    return list(dict.fromkeys(re.findall(r"https?://[^\s\"'<>]+", text)))


def pick_to_start(items, limit):
    free = limit - sum(1 for d in items if d.active)
    return [d for d in items if d.status == "Queued" and not d.active][:max(0, free)]


def next_time(text, now=None):
    """"HH:MM" ka agla waqt. Ghalat format par ValueError."""
    now = now or datetime.datetime.now()
    t = datetime.datetime.strptime(text.strip(), "%H:%M")
    when = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
    return when if when > now else when + datetime.timedelta(days=1)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


class RateLimiter:
    """Saare downloads ki mushtarka speed limit (bytes/second, 0 = unlimited)."""

    def __init__(self):
        self.rate = 0
        self._next = 0.0
        self._lock = threading.Lock()

    def consume(self, amount, stop):
        with self._lock:
            if not self.rate:
                return
            now = time.monotonic()
            self._next = max(self._next, now) + amount / self.rate
            delay = self._next - now
        stop.wait(delay)


VIEWS = ("Sab", "Chal rahe", "Mukammal", "Ruke hue") + tuple(CATEGORIES) + ("Other",)


def matches(view, search, name, status):
    """Sidebar filter aur search ke mutabiq row dikhani hai ya nahi."""
    if search.strip().lower() not in name.lower():
        return False
    if view == "Sab":
        return True
    if view == "Chal rahe":
        return status in ("Queued", "Connecting", "Downloading", "Converting")
    if view == "Mukammal":
        return status == "Completed"
    if view == "Ruke hue":
        return status in ("Paused", "Error", "Cancelled")
    return category(name) == view


def load_json(path, default):
    """JSON parhta hai. Kharab file ko .bad naam se mehfooz rakhta hai."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, type(default)):
            return data
    except FileNotFoundError:
        return default
    except (OSError, ValueError):
        pass
    try:
        os.replace(path, path + ".bad")
    except OSError:
        pass
    return default


def save_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(path + ".tmp", path)


def move(keys, selected, step):
    """Queue priority: chune hue items ko ek jagah upar (-1) ya neeche (+1)."""
    keys = list(keys)
    order = range(len(keys)) if step < 0 else range(len(keys) - 1, -1, -1)
    for i in order:
        j = i + step
        if keys[i] in selected and 0 <= j < len(keys) and keys[j] not in selected:
            keys[i], keys[j] = keys[j], keys[i]
    return keys
