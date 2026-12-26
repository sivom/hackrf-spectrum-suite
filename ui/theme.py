import tkinter as tk
from tkinter import ttk

BG_DARK = "#12161f"
BG_PANEL = "#1b2230"
BG_INPUT = "#252f42"
FG_TEXT = "#e6edf3"
FG_MUTED = "#8b949e"

ACCENT_CYAN = "#00d4ff"
ACCENT_GREEN = "#10b981"
ACCENT_AMBER = "#f59e0b"
ACCENT_RED = "#ef4444"
ACCENT_BLUE = "#3b82f6"
ACCENT_PURPLE = "#8b5cf6"

ROW_EVEN = "#1b2230"
ROW_ODD = "#232c3d"
ROW_SELECT = "#1d4ed8"


def apply_theme(root):
    root.configure(bg=BG_DARK)
    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(".", background=BG_DARK, foreground=FG_TEXT, font=("Segoe UI", 9))
    style.configure("TFrame", background=BG_DARK)
    style.configure("TLabelframe", background=BG_PANEL, foreground=ACCENT_CYAN, bordercolor="#303a4f", relief="solid")
    style.configure("TLabelframe.Label", background=BG_PANEL, foreground=ACCENT_CYAN, font=("Segoe UI", 9, "bold"))
    style.configure("TLabel", background=BG_PANEL, foreground=FG_TEXT)
    style.configure("TCheckbutton", background=BG_PANEL, foreground=FG_TEXT)
    style.map("TCheckbutton", background=[("active", BG_PANEL)])

    style.configure("TNotebook", background=BG_DARK, borderwidth=0)
    style.configure("TNotebook.Tab", background=BG_PANEL, foreground=FG_MUTED, padding=[12, 6], font=("Segoe UI", 9, "bold"))
    style.map("TNotebook.Tab", background=[("selected", ACCENT_BLUE)], foreground=[("selected", "#ffffff")])

    style.configure("TEntry", fieldbackground=BG_INPUT, foreground=ACCENT_CYAN, insertcolor=ACCENT_CYAN)
    style.configure("TSpinbox", fieldbackground=BG_INPUT, foreground="#fbbf24", arrowcolor=FG_TEXT)
    style.configure("TCombobox", fieldbackground=BG_INPUT, foreground=ACCENT_CYAN, selectbackground=ACCENT_BLUE)
    style.map("TCombobox", fieldbackground=[("readonly", BG_INPUT)], foreground=[("readonly", ACCENT_CYAN)])

    style.configure("Horizontal.TScale", background=BG_PANEL, troughcolor="#0f172a", sliderthickness=16)

    style.configure("Treeview", background=ROW_EVEN, fieldbackground=ROW_EVEN, foreground=FG_TEXT, rowheight=24, borderwidth=0)
    style.configure("Treeview.Heading", background="#0f172a", foreground=ACCENT_CYAN, font=("Segoe UI", 9, "bold"), relief="flat")
    style.map("Treeview", background=[("selected", ROW_SELECT)], foreground=[("selected", "#ffffff")])


def color_btn(parent, text, command, bg=ACCENT_BLUE, fg="#ffffff", width=None, state="normal"):
    opts = {
        "text": text,
        "command": command,
        "bg": bg,
        "fg": fg,
        "activebackground": bg,
        "activeforeground": fg,
        "relief": "flat",
        "bd": 0,
        "padx": 10,
        "pady": 4,
        "font": ("Segoe UI", 9, "bold"),
        "cursor": "hand2",
        "state": state,
    }
    if width:
        opts["width"] = width
    return tk.Button(parent, **opts)


def style_treeview_rows(tree):
    tree.tag_configure("even", background=ROW_EVEN, foreground=FG_TEXT)
    tree.tag_configure("odd", background=ROW_ODD, foreground=FG_TEXT)
