"""MyDownloader ka window (Tkinter)."""
import datetime
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import traceback
from tkinter import filedialog, messagebox, simpledialog, ttk
from urllib.parse import urlparse

import popups
import terms
import theme
from downloader import Download, limiter
from features import (VIEWS, extract_links, load_json, matches, move, next_time,
                      pick_to_start, save_json, sha256)
from server import start_server

DATA_DIR = os.path.join(os.path.expanduser("~"), ".mydownloader")
HISTORY = os.path.join(DATA_DIR, "history.json")
SETTINGS = os.path.join(DATA_DIR, "settings.json")
LOG = os.path.join(DATA_DIR, "error.log")
SAVED = ("folder", "mode", "connections", "max_active", "limit", "categorize", "watch",
         "notify", "dark", "start_at")
MODES = {"Video": "video", "Audio (MP3)": "audio", "Dono (Video + MP3)": "both"}


def human(n):
    if n is None:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


class App(tk.Tk):
    def __init__(self):
        theme.enable_dpi()
        super().__init__()
        self.scale = max(1.0, self.winfo_fpixels("1i") / 96)
        self.title("MyDownloader")
        self.geometry(f"{self.px(1100)}x{self.px(660)}")
        self.minsize(self.px(900), self.px(520))
        self.items = {}
        os.makedirs(DATA_DIR, exist_ok=True)
        self.url = tk.StringVar()
        self.search = tk.StringVar()
        self.folder = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Downloads"))
        self.connections = tk.IntVar(value=8)
        self.mode = tk.StringVar(value="Video")
        self.max_active = tk.IntVar(value=3)
        self.limit = tk.IntVar(value=0)
        self.categorize = tk.BooleanVar(value=True)
        self.watch = tk.BooleanVar(value=False)
        self.notify = tk.BooleanVar(value=True)
        self.dark = tk.BooleanVar(value=False)
        self.schedule = tk.BooleanVar(value=False)
        self.start_at = tk.StringVar(value="02:00")
        self.shutdown = tk.BooleanVar(value=False)
        self.view = "Sab"
        self.sort = None
        self.start_time = None
        self.last_clip = ""
        self.batch_items = set()
        self.statuses = {}
        self.incoming = queue.Queue()
        self.server = None
        self.loaded = False
        self.settings_win = None
        self.saved_history = None
        self.load_settings()
        self.build()
        self.theme()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(100, self.first_run)

    def px(self, value):
        return int(value * self.scale)

    def build(self):
        header = ttk.Frame(self, padding=(16, 12, 16, 4))
        header.pack(fill="x")
        ttk.Label(header, text="⬇ MyDownloader", style="Title.TLabel").pack(side="left")
        for text, command in (("⚙ Settings", self.open_settings), ("ℹ Terms", lambda: popups.agreement(self, required=False)),
                              ("◐ Theme", self.toggle_theme),
                              ("+ Bohat se links", self.batch)):
            ttk.Button(header, text=text, command=command).pack(side="right", padx=(8, 0))

        add = ttk.Frame(self, padding=(16, 8))
        add.pack(fill="x")
        add.columnconfigure(0, weight=1)
        self.url_entry = ttk.Entry(add, textvariable=self.url)
        self.url_entry.grid(row=0, column=0, sticky="ew")
        self.url_entry.bind("<Return>", lambda e: self.add())
        ttk.Button(add, text="Paste", command=self.paste).grid(row=0, column=1, padx=(8, 0))
        ttk.Combobox(add, textvariable=self.mode, values=list(MODES), state="readonly",
                     width=20).grid(row=0, column=2, padx=8)
        ttk.Button(add, text="Download", style="Accent.TButton",
                   command=self.add).grid(row=0, column=3)

        tools = ttk.Frame(self, padding=(16, 0, 16, 8))
        tools.pack(fill="x")
        for text, command in (("▶ Resume", lambda: self.each("queue")),
                              ("❚❚ Pause", lambda: self.each("pause")),
                              ("■ Cancel", lambda: self.each("cancel")),
                              ("✕ Hatao", self.remove),
                              ("▶▶ Sab Resume", lambda: self.all_items("queue")),
                              ("❚❚ Sab Pause", lambda: self.all_items("pause")),
                              ("↻ Retry", self.retry_failed),
                              ("▲", lambda: self.move_selected(-1)),
                              ("▼", lambda: self.move_selected(1))):
            ttk.Button(tools, text=text, command=command, width=0).pack(side="left", padx=(0, 5))
        ttk.Entry(add, textvariable=self.search, width=18).grid(row=1, column=2, columnspan=2,
                                                              sticky="ew", padx=(8, 0), pady=(8, 0))
        ttk.Label(add, text="Search:", style="Muted.TLabel").grid(row=1, column=1, sticky="e",
                                                                 pady=(8, 0))
        self.search.trace_add("write", lambda *a: self.show_rows())

        self.status_text = tk.StringVar()
        ttk.Label(self, textvariable=self.status_text, style="Muted.TLabel",
                  padding=(16, 6)).pack(side="bottom", fill="x")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        side = ttk.Frame(body, style="Side.TFrame", padding=(8, 8))
        side.pack(side="left", fill="y")
        self.side_buttons = {}
        for view in VIEWS:
            button = ttk.Button(side, text=view, width=14,
                                command=lambda v=view: self.set_view(v))
            button.pack(fill="x", pady=1)
            self.side_buttons[view] = button

        main = ttk.Frame(body, padding=(12, 0, 16, 0))
        main.pack(side="left", fill="both", expand=True)

        details = ttk.Frame(main, padding=(0, 8, 0, 0))
        details.pack(side="bottom", fill="x")
        self.detail_name = tk.StringVar()
        self.detail_info = tk.StringVar()
        ttk.Label(details, textvariable=self.detail_name, style="Bold.TLabel").pack(anchor="w")
        self.progress = ttk.Progressbar(details, maximum=100)
        self.progress.pack(fill="x", pady=4)
        ttk.Label(details, textvariable=self.detail_info, style="Muted.TLabel").pack(anchor="w")

        table = ttk.Frame(main)
        table.pack(fill="both", expand=True)
        cols = ("name", "size", "progress", "speed", "eta", "status")
        self.tree = ttk.Treeview(table, columns=cols, show="headings")
        for col, title, width in zip(cols, ("NAAM", "SIZE", "PROGRESS", "SPEED", "BAQI", "STATUS"),
                                     (250, 85, 150, 90, 75, 130)):
            self.tree.heading(col, text=title, anchor="w", command=lambda c=col: self.sort_by(c))
            self.tree.column(col, width=self.px(width), minwidth=self.px(60),
                             stretch=col == "name")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.open_file())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_details())
        self.tree.bind("<Delete>", lambda e: self.remove())
        self.bind("<Control-n>", lambda e: self.batch())
        self.bind("<Control-f>", lambda e: self.focus_search(add))

        self.menu = tk.Menu(self, tearoff=0)
        for text, command in (("File kholo", self.open_file), ("Folder kholo", self.open_folder),
                              ("Resume", lambda: self.each("queue")),
                              ("Pause", lambda: self.each("pause")),
                              ("Dobara download", self.again),
                              ("Link copy karo", self.copy_link),
                              ("Saare links export karo", self.export_links),
                              ("Links file se import karo", self.import_links),
                              ("SHA-256 verify karo", self.verify),
                              ("SHA-256", self.checksum),
                              (None, None), ("List se hatao", self.remove),
                              ("File disk se delete karo", self.delete_file)):
            if text:
                self.menu.add_command(label=text, command=command)
            else:
                self.menu.add_separator()
        self.tree.bind("<Button-3>", self.show_menu)

    def focus_search(self, frame):
        for child in frame.winfo_children():
            if str(child.cget("textvariable")) == str(self.search):
                child.focus_set()

    def show_menu(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            if row not in self.tree.selection():
                self.tree.selection_set(row)
            self.menu.tk_popup(event.x_root, event.y_root)

    def report_callback_exception(self, kind, value, trace):
        """Koi bug ho to app band na ho; error log file mein likha jaye."""
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(f"{datetime.datetime.now()}\n")
                traceback.print_exception(kind, value, trace, file=f)
        except OSError:
            pass
        self.status_text.set(f"Error: {value} (tafseel: {LOG})")

    def load_settings(self):
        data = load_json(SETTINGS, {})
        for name in SAVED:
            if name in data:
                var = getattr(self, name)
                old = var.get()
                try:
                    var.set(data[name])
                    var.get()
                except (tk.TclError, ValueError):
                    var.set(old)
        if self.mode.get() not in MODES:
            self.mode.set("Video")

    def save_settings(self):
        data = {}
        for name in SAVED:
            try:
                data[name] = getattr(self, name).get()
            except (tk.TclError, ValueError):
                pass
        try:
            save_json(SETTINGS, data)
        except OSError:
            pass

    def open_settings(self):
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return
        win = self.settings_win = tk.Toplevel(self)
        win.title("Settings")
        win.resizable(False, False)
        win.configure(bg=self.colors["bg"])
        body = ttk.Frame(win, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Download folder").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(body, textvariable=self.folder, width=40).grid(row=0, column=1, padx=8)
        ttk.Button(body, text="Browse", command=self.browse).grid(row=0, column=2)
        for row, (text, var, low, high) in enumerate((
                ("Har file ke parts", self.connections, 1, 16),
                ("Ek saath downloads", self.max_active, 1, 10),
                ("Speed limit KB/s (0 = nahi)", self.limit, 0, 1000000)), 1):
            ttk.Label(body, text=text).grid(row=row, column=0, sticky="w", pady=4)
            ttk.Spinbox(body, from_=low, to=high, textvariable=var, width=10).grid(
                row=row, column=1, sticky="w", padx=8)
        ttk.Label(body, text="Schedule waqt (HH:MM)").grid(row=4, column=0, sticky="w", pady=4)
        ttk.Entry(body, textvariable=self.start_at, width=10).grid(row=4, column=1, sticky="w",
                                                                   padx=8)
        for row, (text, var, command) in enumerate((
                ("Schedule on karo", self.schedule, self.set_schedule),
                ("Auto categories", self.categorize, None),
                ("Clipboard se link pakro", self.watch, None),
                ("Mukammal hone par popup", self.notify, None),
                ("Sab mukammal hone par PC shutdown", self.shutdown, None),
                ("Dark mode", self.dark, self.theme)), 5):
            ttk.Checkbutton(body, text=text, variable=var, command=command or (lambda: None)).grid(
                row=row, column=0, columnspan=3, sticky="w", pady=2)

        def done():
            if self.schedule.get():
                self.set_schedule()
            self.save_settings()
            win.destroy()

        ttk.Button(body, text="Save", style="Accent.TButton", command=done).grid(
            row=11, column=2, pady=(10, 0))
        win.protocol("WM_DELETE_WINDOW", done)

    def toggle_theme(self):
        self.dark.set(not self.dark.get())
        self.theme()
        self.save_settings()

    def first_run(self):
        flag = os.path.join(DATA_DIR, "accepted")
        if not terms.accepted(flag):
            window = popups.agreement(self, required=True)
            self.wait_window(window)
            if not window.accepted:
                self.destroy()
                return
            try:
                terms.accept(flag)
            except OSError as e:
                messagebox.showwarning("Agreement", f"Manzoori save nahi hui: {e}")
        try:
            self.server = start_server(self.incoming.put)
        except OSError:
            if not messagebox.askyesno(
                    "Port masroof", "Shayad MyDownloader pehle se khula hai. Do copies ek saath "
                    "chalane se history kharab ho sakti hai.\n\nPhir bhi kholein? "
                    "(Extension is copy mein nahi chalega)"):
                self.destroy()
                return
        self.load()
        self.loaded = True
        self.refresh()
        self.tick()

    def browse(self):
        chosen = filedialog.askdirectory(initialdir=self.folder.get())
        if chosen:
            self.folder.set(chosen)

    def add(self):
        url = self.url.get().strip()
        if urlparse(url).scheme not in ("http", "https"):
            messagebox.showerror("Ghalat link", "http ya https wala link paste karein.")
            return
        if self.known(url) and not messagebox.askyesno(
                "Pehle se mojood", "Ye link list mein pehle se hai. Dobara download karein?"):
            return
        self.enqueue([url])
        self.url.set("")

    def known(self, url):
        return any(d.url == url and d.status != "Cancelled" for d in self.items.values())

    def import_links(self):
        path = filedialog.askopenfilename(filetypes=[("Text", "*.txt"), ("All", "*.*")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                links = extract_links(f.read())
        except OSError as e:
            messagebox.showerror("Error", str(e))
            return
        new = [u for u in links if not self.known(u)]
        self.enqueue(new)
        messagebox.showinfo("Import", f"{len(new)} link add hue, "
                            f"{len(links) - len(new)} pehle se mojood the.")

    def retry_failed(self):
        for d in self.items.values():
            if d.status == "Error":
                d.queue()

    def move_selected(self, step):
        """List ki tarteeb hi queue ki tarteeb hai."""
        order = move(self.items, set(self.tree.selection()), step)
        self.items = {k: self.items[k] for k in order}
        self.sort = None
        self.show_rows()
        self.save()

    def verify(self):
        d = self.selected()
        if not d or d.status != "Completed":
            messagebox.showinfo("Verify", "Pehle mukammal download select karein.")
            return
        expected = simpledialog.askstring("Verify", "Website par diya SHA-256 paste karein:")
        if expected:
            self.checksum(expected.strip().lower())

    def enqueue(self, urls, folder=None, mode=None, referer=None, status="Queued"):
        parts = max(1, min(16, self.number(self.connections, 8)))
        for url in urls:
            item = Download(url, folder or self.folder.get(), parts, status=status,
                            categorize=self.categorize.get(),
                            mode=mode or MODES[self.mode.get()], referer=referer)
            self.insert(item)
        self.save()

    def number(self, var, default):
        try:
            return var.get()
        except tk.TclError:
            return default

    def batch(self):
        win = tk.Toplevel(self)
        win.title("Bohat se links")
        win.configure(bg=self.colors["bg"])
        ttk.Label(win, text="Har line mein ek link paste karein:").pack(padx=8, pady=4)
        box = tk.Text(win, width=80, height=14, bg=self.colors["card"], fg=self.colors["text"],
                      insertbackground=self.colors["text"], relief="flat", padx=8, pady=8)
        box.pack(fill="both", expand=True, padx=8)

        def accept():
            self.enqueue(extract_links(box.get("1.0", "end")))
            win.destroy()

        ttk.Button(win, text="Queue mein add karo", command=accept).pack(pady=8)

    def set_schedule(self):
        self.start_time = None
        if self.schedule.get():
            try:
                self.start_time = next_time(self.start_at.get())
            except ValueError:
                self.schedule.set(False)
                messagebox.showerror("Ghalat waqt", "Waqt HH:MM mein likhein, maslan 02:30.")

    def theme(self):
        self.colors = c = theme.apply(self, self.dark.get(), self.scale)
        self.menu.configure(bg=c["card"], fg=c["text"], activebackground=c["accent"],
                            activeforeground="#ffffff", borderwidth=0)
        self.tree.tag_configure("alt", background=c["alt"])
        for tag, key in (("Completed", "ok"), ("Error", "bad"), ("Paused", "warn")):
            self.tree.tag_configure(tag, foreground=c[key])
        self.set_view(self.view)

    def set_view(self, view):
        self.view = view
        for name, button in self.side_buttons.items():
            button.configure(style="SideOn.TButton" if name == view else "Side.TButton")
        self.show_rows()

    def sort_by(self, column):
        reverse = bool(self.sort and self.sort[0] == column and not self.sort[1])
        self.sort = (column, reverse)
        self.show_rows()

    def sort_key(self, key):
        d, column = self.items[key], self.sort[0]
        if column in ("size", "speed"):
            return getattr(d, column) or 0
        if column == "progress":
            return 1 if d.status == "Completed" else d.done / d.size if d.size else 0
        if column == "eta":
            return (d.size - d.done) / d.speed if d.speed and d.size else float("inf")
        return str(getattr(d, column)).lower()

    def show_rows(self):
        """Filter, search aur sort ke mutabiq rows tarteeb dena."""
        keys = [k for k, d in self.items.items()
                if matches(self.view, self.search.get(), d.name, d.status)]
        if self.sort:
            keys.sort(key=self.sort_key, reverse=self.sort[1])
        if list(self.tree.get_children()) != keys:
            self.tree.set_children("", *keys)
        for index, key in enumerate(keys):
            status = self.items[key].status
            tags = (status, "alt") if index % 2 else (status,)
            self.tree.item(key, tags=tags)
        hidden = [k for k in self.tree.selection() if k not in keys]
        if hidden:
            self.tree.selection_remove(*hidden)

    def show_details(self):
        d = self.selected()
        if not d:
            self.detail_name.set("Koi download select nahi" if self.items else
                                 "Shuru karne ke liye upar link paste karein")
            self.detail_info.set("")
            self.progress["value"] = 0
            return
        self.detail_name.set(d.name if len(d.name) <= 90 else d.name[:87] + "...")
        where = d.error if d.status == "Error" else d.path or d.url
        self.detail_info.set(f"{d.status}  •  {human(d.done)} / {human(d.size)}  •  "
                             + (where if len(where) <= 90 else "..." + where[-87:]))
        self.progress["value"] = 100 if d.status == "Completed" else (
            d.done * 100 / d.size if d.size else 0)

    def paste(self):
        try:
            self.url.set(self.clipboard_get().strip())
        except tk.TclError:
            pass

    def all_items(self, action):
        for d in self.items.values():
            if action != "queue" or d.status in ("Paused", "Error"):
                getattr(d, action)()

    def export_links(self):
        path = filedialog.asksaveasfilename(defaultextension=".txt",
                                            filetypes=[("Text", "*.txt")])
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.writelines(d.url + "\n" for d in self.items.values())
            except OSError as e:
                messagebox.showerror("Error", str(e))

    def delete_file(self):
        keys = [k for k in self.tree.selection() if self.items[k].status == "Completed"]
        if not keys or not messagebox.askyesno(
                "Delete", f"{len(keys)} mukammal file(s) disk se hamesha ke liye delete karein?"):
            return
        for key in keys:
            d = self.items[key]
            try:
                for path in (d.path, d.audio_path):
                    if path and os.path.exists(path):
                        os.remove(path)
            except OSError as e:
                messagebox.showerror("Error", str(e))
                continue
            self.drop(key)
        self.save()

    def tick(self):
        """Har aadhe second chalta hai; error aane par bhi loop nahi rukta."""
        self.after(500, self.tick)
        limiter.rate = max(0, self.number(self.limit, 0)) * 1024
        if self.start_time and datetime.datetime.now() >= self.start_time:
            self.start_time = None
            self.schedule.set(False)
        items = list(self.items.values())
        if not self.start_time:
            for d in pick_to_start(items, max(1, self.number(self.max_active, 3))):
                d.start()
        if self.watch.get():
            self.check_clipboard()
        self.watch_items(items)
        while not self.incoming.empty():
            request = self.incoming.get()
            popups.file_info(self, request["url"], request["referer"], human, MODES)

    def watch_items(self, items):
        """Mukammal popup aur sab kaam khatam hone par shutdown."""
        for d in items:
            before = self.statuses.get(d)
            if d.active or d.status == "Queued":
                self.batch_items.add(d)
            if d.status == "Completed" and before not in (None, "Completed") and self.notify.get() \
                    and not self.shutdown.get():
                popups.complete(self, d)
            self.statuses[d] = d.status
        if self.batch_items and not any(d.active or d.status == "Queued" for d in items):
            done = all(d.status == "Completed" for d in self.batch_items)
            self.batch_items = set()
            if done and self.shutdown.get():
                self.power_off()

    def copy_link(self):
        d = self.selected()
        if d:
            self.clipboard_clear()
            self.clipboard_append(d.url)
            self.last_clip = d.url

    def again(self):
        d = self.selected()
        if d:
            self.enqueue([d.url], folder=d.folder, mode=d.mode, referer=d.referer)

    def check_clipboard(self):
        try:
            text = self.clipboard_get().strip()
        except tk.TclError:
            return
        if text != self.last_clip:
            self.last_clip = text
            if extract_links(text) == [text]:
                self.url.set(text)
                self.deiconify()
                self.lift()

    def power_off(self):
        self.shutdown.set(False)
        if sys.platform != "win32":
            messagebox.showinfo("Shutdown", "Auto shutdown sirf Windows par hai.")
            return
        self.save()
        subprocess.run(["shutdown", "/s", "/t", "60"], check=False)
        if messagebox.askyesno("Shutdown", "PC 60 second mein band hoga. Rokna hai?"):
            subprocess.run(["shutdown", "/a"], check=False)

    def selected(self):
        keys = self.tree.selection()
        return self.items[keys[0]] if keys else None

    def open_path(self, path):
        try:
            if sys.platform == "win32":
                os.startfile(path)
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])
        except OSError as e:
            messagebox.showerror("Error", str(e))

    def open_file(self):
        d = self.selected()
        if d and d.status == "Completed":
            self.open_path(d.path)

    def open_folder(self):
        d = self.selected()
        folder = os.path.dirname(d.path) if d and d.path else self.folder.get()
        self.open_path(folder)

    def checksum(self, expected=None):
        d = self.selected()
        if not d or d.status != "Completed":
            messagebox.showinfo("SHA-256", "Pehle mukammal download select karein.")
            return
        result = []

        def work():
            try:
                result.append(sha256(d.path))
            except OSError as e:
                result.append(f"Error: {e}")

        def show():
            if not result:
                self.after(200, show)
                return
            self.clipboard_clear()
            self.clipboard_append(result[0])
            self.last_clip = result[0]
            if expected is None:
                messagebox.showinfo("SHA-256 (copy ho gaya)", result[0])
            elif result[0] == expected:
                messagebox.showinfo("Verify", "Checksum match ho gaya. File theek hai.")
            else:
                messagebox.showwarning("Verify", "Checksum match NAHI hua!\n\n" + result[0])

        threading.Thread(target=work, daemon=True).start()
        show()

    def insert(self, item):
        self.items[self.tree.insert("", "end")] = item
        self.statuses[item] = item.status
        self.show_rows()

    def each(self, action):
        for key in self.tree.selection():
            getattr(self.items[key], action)()

    def drop(self, key):
        d = self.items.pop(key)
        self.statuses.pop(d, None)
        self.batch_items.discard(d)
        self.tree.delete(key)

    def remove(self):
        keys = self.tree.selection()
        if not keys or not messagebox.askyesno(
                "Hatao", f"{len(keys)} item list se hatayein? Mukammal files disk par rahengi."):
            return
        busy = False
        for key in keys:
            d = self.items[key]
            if d.active:
                busy = True
                continue
            d.cancel()  # adhoori .part files saaf karta hai
            self.drop(key)
        if busy:
            messagebox.showinfo("Chal raha hai", "Chalte downloads pehle Pause ya Cancel karein.")
        self.show_rows()
        self.save()

    def refresh(self):
        self.after(1000, self.refresh)
        for key, d in self.items.items():
            ratio = 1 if d.status == "Completed" else d.done / d.size if d.size else None
            progress = "-"
            if ratio is not None:
                filled = int(ratio * 10)
                progress = "■" * filled + "□" * (10 - filled) + f" {ratio * 100:.0f}%"
            eta = "-"
            if d.speed and d.size:
                seconds = int((d.size - d.done) / d.speed)
                eta = f"{seconds // 3600:02}:{seconds % 3600 // 60:02}:{seconds % 60:02}"
            values = (d.name, human(d.size), progress,
                      human(d.speed) + "/s" if d.speed else "-", eta, d.status)
            self.tree.item(key, values=values)
        self.show_rows()
        self.show_details()
        active = sum(d.active for d in self.items.values())
        waiting = sum(d.status == "Queued" for d in self.items.values())
        speed = sum(d.speed for d in self.items.values())
        text = f"Chal rahe: {active}   Queue: {waiting}   Kul speed: {human(speed)}/s"
        if self.start_time:
            text += f"   Schedule: {self.start_time:%H:%M}"
        text += "   Extension: tayyar" if self.server else "   Extension: band"
        self.status_text.set(text)
        self.save()

    def load(self):
        for row in load_json(HISTORY, []):
            try:
                if row["status"] in ("Connecting", "Downloading", "Converting"):
                    row["status"] = "Paused"
                self.insert(Download(**row))
            except (KeyError, TypeError, ValueError):
                continue  # ek kharab entry baqi history ko zaya na kare

    def save(self):
        data = [d.to_dict() for d in self.items.values()]
        if data != self.saved_history:
            try:
                save_json(HISTORY, data)
                self.saved_history = data
            except OSError:
                pass

    def close(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if not self.loaded:
            self.destroy()
            return
        self.save_settings()
        queued = [d for d in self.items.values() if d.status == "Queued"]
        for d in self.items.values():
            d.pause()
        for d in self.items.values():
            d.wait(3)
        for d in queued:
            d.status = "Queued"
        self.save()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
