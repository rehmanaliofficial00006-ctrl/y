"""Rang, fonts aur ttk styles."""
import sys
from tkinter import font, ttk

LIGHT = {"bg": "#f4f6fb", "card": "#ffffff", "side": "#e9edf5", "text": "#1d2433",
         "muted": "#667085", "accent": "#2563eb", "accent2": "#1d4ed8", "hover": "#dde5f5",
         "alt": "#f8faff", "ok": "#15803d", "bad": "#b91c1c", "warn": "#a16207"}
DARK = {"bg": "#14171f", "card": "#1d212c", "side": "#181c26", "text": "#e6e9f0",
        "muted": "#98a2b8", "accent": "#3b82f6", "accent2": "#2563eb", "hover": "#2b3242",
        "alt": "#212634", "ok": "#4ade80", "bad": "#f87171", "warn": "#facc15"}


def enable_dpi():
    """Windows par dhundla window na ho. Tk() banane se pehle chalayein."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (OSError, AttributeError):
            pass


def apply(root, dark, scale):
    c = DARK if dark else LIGHT
    family = "Segoe UI" if sys.platform == "win32" else "Helvetica"
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
        font.nametofont(name).configure(family=family, size=10)
    s = ttk.Style(root)
    s.theme_use("clam")
    root.configure(bg=c["bg"])
    s.configure(".", background=c["bg"], foreground=c["text"], fieldbackground=c["card"],
                bordercolor=c["hover"], lightcolor=c["hover"], darkcolor=c["hover"],
                troughcolor=c["side"], insertcolor=c["text"], arrowcolor=c["text"],
                selectbackground=c["accent"], selectforeground="#ffffff")
    s.configure("TButton", background=c["card"], padding=(12, 6), relief="flat")
    s.map("TButton", background=[("pressed", c["hover"]), ("active", c["hover"])])
    s.configure("Accent.TButton", background=c["accent"], foreground="#ffffff",
                bordercolor=c["accent"], lightcolor=c["accent"], darkcolor=c["accent"])
    s.map("Accent.TButton", background=[("pressed", c["accent2"]), ("active", c["accent2"])])
    s.configure("Side.TFrame", background=c["side"])
    for style, bg, fg in (("Side.TButton", c["side"], c["text"]),
                          ("SideOn.TButton", c["accent"], "#ffffff")):
        s.configure(style, background=bg, foreground=fg, anchor="w", borderwidth=0,
                    bordercolor=bg, lightcolor=bg, darkcolor=bg, padding=(14, 7))
        s.map(style, background=[("active", c["hover"] if style == "Side.TButton" else bg)])
    s.configure("Title.TLabel", font=(family, 16, "bold"))
    s.configure("Bold.TLabel", font=(family, 10, "bold"))
    s.configure("Muted.TLabel", foreground=c["muted"])
    s.configure("TEntry", padding=6)
    s.configure("TCombobox", padding=5)
    s.map("TCombobox", fieldbackground=[("readonly", c["card"])],
          foreground=[("readonly", c["text"])])
    s.configure("TSpinbox", padding=4)
    s.map("TCheckbutton", background=[("active", c["bg"])])
    s.configure("TCheckbutton", indicatorbackground=c["card"], indicatorforeground=c["accent"])
    s.configure("Treeview", background=c["card"], fieldbackground=c["card"],
                foreground=c["text"], rowheight=int(30 * scale), borderwidth=0)
    s.map("Treeview", background=[("selected", c["accent"])], foreground=[("selected", "#ffffff")])
    s.configure("Treeview.Heading", background=c["side"], foreground=c["muted"],
                relief="flat", padding=6, font=(family, 9, "bold"))
    s.map("Treeview.Heading", background=[("active", c["hover"])])
    s.configure("Horizontal.TProgressbar", background=c["accent"], troughcolor=c["side"],
                bordercolor=c["side"], lightcolor=c["accent"], darkcolor=c["accent"])
    root.option_add("*TCombobox*Listbox.background", c["card"])
    root.option_add("*TCombobox*Listbox.foreground", c["text"])
    return c
