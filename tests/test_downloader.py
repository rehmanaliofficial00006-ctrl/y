import os
import re
import sys
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import datetime
import json
import urllib.error
import urllib.request
from server import start_server
from downloader import Download, limiter, safe_name
import terms
from features import move
from downloader import encode_url
from media import find_ffmpeg
from features import load_json, matches, save_json, category, extract_links, next_time, pick_to_start

DATA = os.urandom(5 * 1024 * 1024)
VIDEO = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/missing":
            self.send_error(404)
            return
        if self.path == "/page":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", "5")
            self.end_headers()
            self.wfile.write(b"<html")
            return
        if self.path.startswith("/broken"):
            self.protocol_version = "HTTP/1.1"
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            VIDEO["broken"] = VIDEO.get("broken", 0) + 1
            if VIDEO["broken"] == 2:
                self.wfile.write(b"10\r\nabc")
            else:
                self.wfile.write(b"3\r\nabc\r\n0\r\n\r\n")
            return
        data = VIDEO.get("data", DATA) if self.path == "/clip.mp4" else DATA
        match = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        if match and self.path != "/norange.bin":
            start = int(match[1])
            end = int(match[2] or len(data) - 1)
            end = min(end, len(data) - 1)
            body = data[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
        else:
            body = data
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            for i in range(0, len(body), 65536):
                self.wfile.write(body[i:i + 65536])
                if self.path == "/slow.bin":
                    time.sleep(0.05)
        except OSError:
            pass


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_download(self, path):
        d = Download(self.base + path, self.tmp.name, 4)
        d.start()
        d.wait(30)
        return d

    def check(self, d):
        self.assertEqual(d.status, "Completed", d.error)
        with open(d.path, "rb") as f:
            self.assertEqual(f.read(), DATA)

    def test_multipart(self):
        d = self.run_download("/file.bin")
        self.check(d)
        self.assertEqual(len(d.segments), 4)

    def test_no_range(self):
        self.check(self.run_download("/norange.bin"))

    def test_pause_and_resume_after_restart(self):
        d = Download(self.base + "/slow.bin", self.tmp.name, 4)
        d.start()
        while d.done < 500000:
            time.sleep(0.02)
        d.pause()
        d.wait(30)
        self.assertEqual(d.status, "Paused")
        again = Download(**d.to_dict())
        self.assertGreater(again.done, 0)
        again.start()
        again.wait(30)
        self.check(again)

    def test_cancel_removes_files(self):
        d = Download(self.base + "/slow.bin", self.tmp.name, 4)
        d.start()
        while d.done < 100000:
            time.sleep(0.02)
        d.cancel()
        d.wait(30)
        self.assertEqual(d.status, "Cancelled")
        self.assertEqual(os.listdir(self.tmp.name), [])

    def test_missing_file(self):
        self.assertEqual(self.run_download("/missing").status, "Error")

    def test_safe_name(self):
        self.assertEqual(safe_name("../../a?b.txt"), "a_b.txt")
        self.assertEqual(safe_name("CON.txt"), "_CON.txt")

    def test_category_folder(self):
        d = Download(self.base + "/song.mp3", self.tmp.name, 4, categorize=True)
        d.start()
        d.wait(30)
        self.check(d)
        self.assertEqual(os.path.basename(os.path.dirname(d.path)), "Music")

    def test_speed_limit(self):
        limiter.rate = 5 * 1024 * 1024
        self.addCleanup(setattr, limiter, "rate", 0)
        began = time.time()
        self.check(self.run_download("/file.bin"))
        self.assertGreater(time.time() - began, 0.8)

    def test_queue(self):
        items = [Download(self.base + "/a", self.tmp.name, status="Queued") for _ in range(3)]
        self.assertEqual(pick_to_start(items, 2), items[:2])
        items[0].pause()
        self.assertEqual(items[0].status, "Paused")

    def test_helpers(self):
        self.assertEqual(category("a.ZIP"), "Compressed")
        self.assertEqual(category("a"), "Other")
        self.assertEqual(extract_links("x http://a/1\nhttp://a/1 https://b/2"),
                         ["http://a/1", "https://b/2"])
        now = datetime.datetime(2026, 1, 1, 12, 0)
        self.assertEqual(next_time("11:00", now).day, 2)
        self.assertEqual(next_time("13:00", now).day, 1)

    def test_links_with_space_and_unicode(self):
        self.check(self.run_download("/my file.bin"))
        self.check(self.run_download("/\u0641\u0627\u0626\u0644.bin"))
        self.assertEqual(encode_url("http://a/x%20y?q=1&b=2"), "http://a/x%20y?q=1&b=2")

    def test_broken_response_is_retried(self):
        d = self.run_download("/broken.bin")
        self.assertEqual(d.status, "Completed", d.error)

    def test_completed_item_after_restart(self):
        again = Download(**self.run_download("/file.bin").to_dict())
        self.assertEqual(again.size, len(DATA))

    def test_existing_file_not_overwritten(self):
        d = Download(self.base + "/slow.bin", self.tmp.name, 4)
        d.start()
        while d.done < 100000:
            time.sleep(0.02)
        mine = d.path
        with open(mine, "w") as f:
            f.write("mine")
        d.wait(30)
        self.check(d)
        self.assertNotEqual(d.path, mine)
        with open(mine) as f:
            self.assertEqual(f.read(), "mine")

    def test_empty_folder_and_audio_path(self):
        self.assertTrue(Download("http://a/b", "  ").folder)
        saved = Download("http://a/b", "x", audio_path="y.mp3").to_dict()
        self.assertEqual(Download(**saved).audio_path, "y.mp3")

    def test_queue_priority(self):
        self.assertEqual(move("abc", {"c"}, -1), list("acb"))
        self.assertEqual(move("abc", {"a", "b"}, 1), list("cab"))
        self.assertEqual(move("abc", {"a"}, -1), list("abc"))

    def test_agreement_version(self):
        path = os.path.join(self.tmp.name, "accepted")
        self.assertFalse(terms.accepted(path))
        open(path, "w").close()  # purani khali manzoori: dobara poochna hai
        self.assertFalse(terms.accepted(path))
        terms.accept(path)
        self.assertTrue(terms.accepted(path))

    def test_filters(self):
        self.assertTrue(matches("Video", "mov", "Movie.mp4", "Paused"))
        self.assertTrue(matches("Ruke hue", "", "a.zip", "Error"))
        self.assertFalse(matches("Mukammal", "", "a.zip", "Paused"))
        self.assertFalse(matches("Sab", "zzz", "a.zip", "Paused"))

    def test_json_storage(self):
        path = os.path.join(self.tmp.name, "x.json")
        self.assertEqual(load_json(path, []), [])
        save_json(path, [1])
        self.assertEqual(load_json(path, []), [1])
        with open(path, "w") as f:
            f.write("{broken")
        self.assertEqual(load_json(path, []), [])
        self.assertTrue(os.path.exists(path + ".bad"))

    def test_web_page_rejected(self):
        d = self.run_download("/page")
        self.assertEqual(d.status, "Error")
        self.assertEqual(os.listdir(self.tmp.name), [])

    def test_extension_server(self):
        got = []
        server = start_server(got.append, port=0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def post(url, **headers):
            request = urllib.request.Request(
                f"http://127.0.0.1:{server.server_port}/add",
                json.dumps({"url": url}).encode(), headers)
            try:
                with urllib.request.urlopen(request, timeout=5) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code

        good = {"X-MyDownloader": "1", "Origin": "chrome-extension://abc"}
        self.assertEqual(post("https://a/b.zip", **good), 200)
        self.assertEqual(post("https://a/b.zip"), 403)
        self.assertEqual(post("https://a/b.zip", **{**good, "Origin": "https://evil.test"}), 403)
        self.assertEqual(post("file:///etc/passwd", **good), 400)
        self.assertEqual(got, [{"url": "https://a/b.zip", "referer": ""}])

    @unittest.skipUnless(find_ffmpeg(), "FFmpeg nahi hai")
    def test_audio_modes(self):
        source = os.path.join(self.tmp.name, "source.mp4")
        subprocess.run([find_ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=duration=2:size=160x120", "-f", "lavfi", "-i",
                        "sine=duration=2", "-shortest", source], check=True)
        with open(source, "rb") as f:
            VIDEO["data"] = f.read()
        for mode in ("video", "audio", "both"):
            d = Download(self.base + "/clip.mp4", os.path.join(self.tmp.name, mode), mode=mode)
            d.start()
            d.wait(60)
            self.assertEqual(d.status, "Completed", d.error)
            files = sorted(n for _, _, names in os.walk(d.folder) for n in names)
            expected = {"video": ["clip.mp4"], "audio": ["clip.mp3"],
                        "both": ["clip.mp3", "clip.mp4"]}[mode]
            self.assertEqual(files, expected)

    @unittest.skipUnless(sys.platform == "win32", "GUI test sirf Windows par")
    def test_window_opens(self):
        import app
        saved = app.DATA_DIR, app.HISTORY, app.SETTINGS
        self.addCleanup(lambda: (setattr(app, "DATA_DIR", saved[0]), setattr(app, "HISTORY", saved[1]),
                                 setattr(app, "SETTINGS", saved[2])))
        app.DATA_DIR = self.tmp.name
        app.HISTORY = os.path.join(self.tmp.name, "history.json")
        app.SETTINGS = os.path.join(self.tmp.name, "settings.json")
        App = app.App
        window = App()
        self.addCleanup(window.destroy)
        errors = []
        window.report_callback_exception = lambda *a: errors.append(a)
        window.insert(Download("https://example.com/a.zip", self.tmp.name))
        window.refresh()
        window.tree.selection_set(window.tree.get_children()[0])
        window.show_details()
        window.toggle_theme()
        window.toggle_theme()
        window.open_settings()
        window.batch()
        import popups
        popups.agreement(window, required=False)
        for column in ("name", "size", "progress", "speed", "eta", "status"):
            window.sort_by(column)
        window.set_view("Video")
        self.assertEqual(window.tree.get_children(), ())
        window.set_view("Sab")
        window.retry_failed()
        window.move_selected(1)
        window.focus_search(window.url_entry.master)
        window.tick()
        window.update()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
