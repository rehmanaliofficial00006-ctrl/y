"""Download engine: multi-part, pause, resume, retry. Sirf standard library."""
import http.client
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from features import RateLimiter, category
from media import to_mp3

CHUNK = 64 * 1024
RETRIES = 5
TIMEOUT = 30
MIN_SEGMENT = 1024 * 1024
HEADERS = {"User-Agent": "MyDownloader/1.0", "Accept-Encoding": "identity"}
_name_lock = threading.Lock()
limiter = RateLimiter()


def safe_name(name):
    name = os.path.basename(name.replace("\\", "/"))
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    if re.match(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", name, re.I):
        name = "_" + name
    return name[-150:] or "download.bin"


def unique_path(folder, name):
    stem, ext = os.path.splitext(name)
    path, n = os.path.join(folder, name), 1
    while os.path.exists(path) or os.path.exists(path + ".part"):
        path = os.path.join(folder, f"{stem} ({n}){ext}")
        n += 1
    return path


def encode_url(url):
    """Space aur Urdu jaise harf wale links ko sahi URL banata hai."""
    return urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~")


def open_url(url, start=None, end=None, referer=None):
    headers = dict(HEADERS)
    if referer:
        headers["Referer"] = encode_url(referer)
    if start is not None:
        headers["Range"] = f"bytes={start}-{'' if end is None else end}"
    return urllib.request.urlopen(urllib.request.Request(encode_url(url), headers=headers), timeout=TIMEOUT)


def probe(url, referer=None):
    """File ka naam, size aur range support maloom karta hai."""
    try:
        resp = open_url(url, 0, 0, referer)
    except urllib.error.HTTPError as e:
        if e.code != 416:
            raise
        resp = open_url(url, referer=referer)
    with resp:
        size, ranges = None, False
        match = re.match(r"bytes 0-0/(\d+)", resp.headers.get("Content-Range", ""))
        if resp.status == 206 and match:
            size, ranges = int(match.group(1)), True
        elif resp.headers.get("Content-Length"):
            size = int(resp.headers["Content-Length"])
        name = resp.headers.get_filename()
        page = (not name and resp.headers.get_content_type() == "text/html"
                and not urllib.parse.urlparse(url).path.lower().endswith((".html", ".htm")))
        if not name:
            name = urllib.parse.unquote(urllib.parse.urlparse(resp.geturl()).path.rsplit("/", 1)[-1])
        tag = resp.headers.get("ETag") or resp.headers.get("Last-Modified")
    return safe_name(name or ""), size, ranges, tag, page


class Download:
    def __init__(self, url, folder, connections=8, path=None, status="Paused", categorize=False,
                 mode="video", referer=None, audio_path=None):
        folder = folder.strip() or os.path.join(os.path.expanduser("~"), "Downloads")
        self.url, self.folder, self.connections = url, folder, connections
        self.path = path
        self.categorize = categorize
        self.mode = mode  # video, audio, both
        self.audio_path = audio_path
        self.referer = referer
        self.status, self.error = status, ""
        self.size, self.done, self.speed = None, 0, 0.0
        self.segments, self.tag, self.ranges = [], None, False
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread = None
        self._cancelled = False
        self._failure = None
        if path and status != "Completed":
            self._load_state()
        elif path and os.path.isfile(path):
            self.size = self.done = os.path.getsize(path)

    @property
    def name(self):
        return os.path.basename(self.path) if self.path else self.url

    @property
    def active(self):
        return bool(self._thread and self._thread.is_alive())

    def start(self):
        if self.active or self.status in ("Completed", "Cancelled"):
            return
        self._stop.clear()
        self._cancelled, self._failure, self.error = False, None, ""
        self.status = "Connecting"
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def queue(self):
        if not self.active and self.status not in ("Completed", "Cancelled"):
            self.status, self.error = "Queued", ""

    def pause(self):
        if self.active:
            self._stop.set()
        elif self.status == "Queued":
            self.status = "Paused"

    def cancel(self):
        if self.status == "Completed":
            return
        # download mukammal ho chuka ho to sirf conversion rukti hai
        self._cancelled = True
        self._stop.set()
        if not self.active:
            self._cleanup()

    def wait(self, timeout=None):
        if self._thread:
            self._thread.join(timeout)

    def to_dict(self):
        return {"url": self.url, "folder": self.folder, "connections": self.connections,
                "path": self.path, "status": self.status, "categorize": self.categorize, "mode": self.mode, "referer": self.referer, "audio_path": self.audio_path}

    def _load_state(self):
        try:
            with open(self.path + ".part.json", encoding="utf-8") as f:
                s = json.load(f)
            if os.path.exists(self.path + ".part"):
                self.size, self.tag, self.segments = s["size"], s["tag"], s["segments"]
                self.done = sum(seg[2] for seg in self.segments)
        except (OSError, ValueError, KeyError):
            pass

    def _save_state(self):
        with self._lock:
            data = {"size": self.size, "tag": self.tag, "segments": [list(s) for s in self.segments]}
        tmp = self.path + ".part.json.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, self.path + ".part.json")

    def _cleanup(self):
        if self.path:
            for suffix in (".part", ".part.json"):
                try:
                    os.remove(self.path + suffix)
                except OSError:
                    pass
        self.status, self.speed = "Cancelled", 0.0

    def _retry(self, action):
        """Error par dobara koshish; progress ho to ginti reset."""
        failures = 0
        while not self._stop.is_set():
            before = self.done
            try:
                return action()
            except (OSError, ValueError, http.client.HTTPException) as e:
                permanent = isinstance(e, urllib.error.HTTPError) and 400 <= e.code < 500 and e.code != 429
                failures = 1 if self.done > before else failures + 1
                if permanent or failures >= RETRIES:
                    raise
                self._stop.wait(min(2 ** failures, 15))

    def _prepare(self):
        info = self._retry(lambda: probe(self.url, self.referer))
        if info is None:
            return
        name, size, ranges, tag, page = info
        if page:
            raise ValueError("Ye web page ka link hai, direct file ka nahi")
        resumable = (ranges and self.segments and size == self.size and tag == self.tag
                     and os.path.exists(self.path + ".part"))
        self.size, self.tag, self.ranges = size, tag, ranges
        with _name_lock:
            if not self.path:
                folder = os.path.join(self.folder, category(name)) if self.categorize else self.folder
                os.makedirs(folder, exist_ok=True)
                self.path = unique_path(folder, name)
                open(self.path + ".part", "wb").close()
        if resumable:
            return
        if ranges and size:
            count = max(1, min(self.connections, size // MIN_SEGMENT))
            step = size // count
            self.segments = [[i * step, size - 1 if i == count - 1 else (i + 1) * step - 1, 0]
                             for i in range(count)]
        else:
            self.segments = [[0, size - 1 if size else None, 0]]
        self.done = 0
        with open(self.path + ".part", "wb") as f:
            if ranges and size:
                f.truncate(size)

    def _fetch(self, seg):
        start, end, _ = seg
        if not self.ranges:  # server resume support nahi karta
            with self._lock:
                self.done -= seg[2]
                seg[2] = 0
        length = None if end is None else end - start + 1
        if length is not None and seg[2] >= length and self.ranges:
            return
        offset = start + seg[2]
        resp = (open_url(self.url, offset, end, self.referer) if self.ranges
                else open_url(self.url, referer=self.referer))
        with resp, open(self.path + ".part", "r+b", buffering=0) as f:
            if self.ranges and (resp.status != 206 or
                                not resp.headers.get("Content-Range", "").startswith(f"bytes {offset}-")):
                raise ValueError("Server ne ghalat range bheji")
            f.seek(offset)
            if not self.ranges:
                f.truncate()
            while not self._stop.is_set():
                chunk = max(1024, min(CHUNK, limiter.rate // 8)) if limiter.rate else CHUNK
                want = chunk if length is None else min(chunk, length - seg[2])
                if want <= 0:
                    return
                data = resp.read(want)
                if not data:
                    if length is None:
                        return
                    raise ValueError("Connection beech mein toot gaya")
                view = memoryview(data)
                while view:
                    view = view[f.write(view):]
                with self._lock:
                    seg[2] += len(data)
                    self.done += len(data)
                limiter.consume(len(data), self._stop)

    def _worker(self, seg):
        try:
            self._retry(lambda: self._fetch(seg))
        except Exception as e:
            self._failure = self._failure or e
            self._stop.set()

    def _downloaded(self):
        return bool(self.path and os.path.isfile(self.path)
                    and not os.path.exists(self.path + ".part"))

    def _make_audio(self):
        """Mode audio/both mein video se MP3. Pause/cancel par video mehfooz rehti hai."""
        if self.mode == "video" or category(self.path) != "Video":
            self.status = "Completed"
            return
        self.status, self.speed = "Converting", 0.0
        folder = os.path.join(self.folder, "Music") if self.categorize else os.path.dirname(self.path)
        os.makedirs(folder, exist_ok=True)
        stem = os.path.splitext(self.name)[0]
        with _name_lock:
            target = unique_path(folder, stem + ".mp3")
            open(target + ".part", "wb").close()
        try:
            finished = to_mp3(self.path, target + ".part", self._stop)
            if finished:
                os.replace(target + ".part", target)
        finally:
            if os.path.exists(target + ".part"):
                os.remove(target + ".part")
        if not finished:
            self.status = "Cancelled" if self._cancelled else "Paused"
            return
        if self.mode == "audio":
            os.remove(self.path)
            self.path = target
            self.size = self.done = os.path.getsize(target)
        else:
            self.audio_path = target
        self.status = "Completed"

    def _run(self):
        try:
            if self._downloaded():  # sirf MP3 banana baqi hai
                self.size = self.done = os.path.getsize(self.path)
                self._make_audio()
                return
            self._prepare()
            if not self._stop.is_set():
                self.status = "Downloading"
                workers = [threading.Thread(target=self._worker, args=(s,), daemon=True)
                           for s in self.segments]
                for w in workers:
                    w.start()
                last_done, last_time = self.done, time.time()
                while any(w.is_alive() for w in workers):
                    time.sleep(0.2)
                    now = time.time()
                    if now - last_time >= 1:
                        self.speed = max(0, self.done - last_done) / (now - last_time)
                        last_done, last_time = self.done, now
                        self._save_state()
            if self._cancelled:
                self._cleanup()
                return
            if self._failure:
                raise self._failure
            complete = self.segments and (
                self.done == self.size if self.size is not None else not self._stop.is_set())
            if complete:
                with _name_lock:
                    if os.path.exists(self.path):  # beech mein isi naam ki file aa gayi
                        final = unique_path(os.path.dirname(self.path), self.name)
                    else:
                        final = self.path
                    os.replace(self.path + ".part", final)
                try:
                    os.remove(self.path + ".part.json")
                except OSError:
                    pass
                self.path = final
                self._make_audio()
            else:
                if self.segments:
                    self._save_state()
                self.status = "Paused"
        except Exception as e:
            if self._cancelled:
                self._cleanup()
                return
            if self.path and self.segments and not self._downloaded():
                try:
                    self._save_state()
                except OSError:
                    pass
            self.error, self.status = str(e), "Error"
        finally:
            self.speed = 0.0
