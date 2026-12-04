"""IDM jaise popup windows."""
import os
import threading
import tkinter as tk
from tkinter import filedialog, ttk

import terms
from downloader import probe


def _window(app, title):
    win = tk.Toplevel(app)
    win.title(title)
    win.resizable(False, False)
    win.configure(bg=app.cget("bg"))
    body = ttk.Frame(win, padding=12)
    body.pack(fill="both", expand=True)
    win.attributes("-topmost", True)
    win.after(50, lambda: (win.lift(), win.focus_force()))
    return win, body


def file_info(app, url, referer, human, modes):
    """Browser se link aane par: Abhi download / Baad mein / Cancel."""
    win, body = _window(app, "Download File Info")
    info = tk.StringVar(value="File ki maloomat li ja rahi hai...")
    folder = tk.StringVar(value=app.folder.get())
    mode = tk.StringVar(value=app.mode.get())
    shown = url if len(url) <= 90 else url[:87] + "..."
    ttk.Label(body, text=shown).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(body, textvariable=info, wraplength=520).grid(row=1, column=0, columnspan=3,
                                                          sticky="w", pady=8)
    ttk.Label(body, text="Folder:").grid(row=2, column=0, sticky="w")
    ttk.Entry(body, textvariable=folder, width=55).grid(row=2, column=1, padx=6)

    def browse():
        chosen = filedialog.askdirectory(parent=win, initialdir=folder.get())
        if chosen:
            folder.set(chosen)

    ttk.Button(body, text="Browse", command=browse).grid(row=2, column=2)
    ttk.Label(body, text="Type:").grid(row=3, column=0, sticky="w", pady=6)
    ttk.Combobox(body, textvariable=mode, values=list(modes), state="readonly",
                 width=22).grid(row=3, column=1, sticky="w", padx=6)

    def accept(status):
        app.enqueue([url], folder=folder.get(), mode=modes[mode.get()], referer=referer,
                    status=status)
        win.destroy()

    bar = ttk.Frame(body)
    bar.grid(row=4, column=0, columnspan=3, pady=(8, 0))
    for text, command in (("Download Now", lambda: accept("Queued")),
                          ("Download Later", lambda: accept("Paused")),
                          ("Cancel", win.destroy)):
        ttk.Button(bar, text=text, command=command,
                   style="Accent.TButton" if text == "Download Now" else "TButton").pack(
                       side="left", padx=6)

    result = []

    def work():
        try:
            name, size, ranges, _, page = probe(url, referer)
            if page:
                result.append("Khabardar: ye web page ka link lagta hai, direct file ka nahi.")
            else:
                result.append(f"Naam: {name}\nSize: {human(size)}\n"
                              f"Resume: {'Haan' if ranges else 'Nahi'}")
        except Exception as e:
            result.append(f"Maloomat nahi mili: {e}")

    def show():
        if not win.winfo_exists():
            return
        if result:
            info.set(result[0])
        else:
            win.after(200, show)

    threading.Thread(target=work, daemon=True).start()
    show()


def complete(app, item):
    win, body = _window(app, "Download Mukammal")
    ttk.Label(body, text=f"{item.name}\n{item.path}", wraplength=520).pack(anchor="w")
    bar = ttk.Frame(body)
    bar.pack(pady=(10, 0))

    def run(path):
        app.open_path(path)
        win.destroy()

    for text, command in (("File kholo", lambda: run(item.path)),
                          ("Folder kholo", lambda: run(os.path.dirname(item.path))),
                          ("Band karo", win.destroy)):
        ttk.Button(bar, text=text, command=command).pack(side="left", padx=6)


def agreement(app, required):
    """Agreement window. required=True par user ko qabool ya inkar karna hota hai."""
    win = tk.Toplevel(app)
    win.title("User Agreement")
    win.configure(bg=app.colors["bg"])
    win.geometry(f"{app.px(660)}x{app.px(520)}")
    win.accepted = False
    body = ttk.Frame(win, padding=12)
    body.pack(fill="both", expand=True)

    bar = ttk.Frame(body)
    bar.pack(side="bottom", fill="x", pady=(10, 0))
    if required:
        agreed = tk.BooleanVar(value=False)

        def accept():
            win.accepted = True
            win.destroy()

        button = ttk.Button(bar, text="Accept", style="Accent.TButton", command=accept,
                            state="disabled")
        button.pack(side="right")
        ttk.Button(bar, text="Decline", command=win.destroy).pack(side="right", padx=8)
        ttk.Checkbutton(body, text="Maine parh liya hai aur main in sharait se muttafiq hoon "
                        "(I agree)", variable=agreed,
                        command=lambda: button.configure(
                            state="normal" if agreed.get() else "disabled")).pack(
                                side="bottom", anchor="w", pady=(8, 0))
    else:
        ttk.Button(bar, text="Band karo", command=win.destroy).pack(side="right")

    scroll = ttk.Scrollbar(body, orient="vertical")
    scroll.pack(side="right", fill="y")
    text = tk.Text(body, wrap="word", relief="flat", padx=12, pady=10,
                   bg=app.colors["card"], fg=app.colors["text"], yscrollcommand=scroll.set)
    text.insert("1.0", terms.TEXT)
    text.configure(state="disabled")
    text.pack(side="left", fill="both", expand=True)
    scroll.configure(command=text.yview)

    win.lift()
    win.focus_force()
    if required:
        win.protocol("WM_DELETE_WINDOW", win.destroy)
        win.wait_visibility()
        win.grab_set()
    return win
