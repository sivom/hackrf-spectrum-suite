import tkinter as tk
from tkinter import ttk

# Soft Charcoal & Slate Surfaces
BG_DARK = "#1e222a"
BG_PANEL = "#262b36"
BG_INPUT = "#2e3440"
FG_TEXT = "#d8dee9"
FG_MUTED = "#9099a8"

# Desaturated Pastel Accents (Names preserved for compatibility)
ACCENT_CYAN = "#88c0d0"     # Soft Ice Blue
ACCENT_GREEN = "#a3be8c"    # Sage Green
ACCENT_AMBER = "#ebcb8b"    # Muted Sand / Ochre
ACCENT_RED = "#bf616a"      # Soft Terracotta
ACCENT_BLUE = "#5e81ac"     # Dusty Steel Blue
ACCENT_PURPLE = "#b48ead"   # Muted Mauve

# Treeview & Table Rows
ROW_EVEN = "#262b36"
ROW_ODD = "#2c323f"
ROW_SELECT = "#4c566a"

# Internal UI Borders & Troughs
BORDER_SUBTLE = "#3b4252"
TROUGH_DARK = "#191c24"


def apply_theme(root):
    root.configure(bg=BG_DARK)
    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(".", background=BG_DARK, foreground=FG_TEXT, font=("Segoe UI", 9))
    style.configure("TFrame", background=BG_DARK)
    style.configure(
        "TLabelframe",
        background=BG_PANEL,
        foreground=ACCENT_CYAN,
        bordercolor=BORDER_SUBTLE,
        relief="solid",
    )
    style.configure(
        "TLabelframe.Label",
        background=BG_PANEL,
        foreground=ACCENT_CYAN,
        font=("Segoe UI", 9, "bold"),
    )
    style.configure("TLabel", background=BG_PANEL, foreground=FG_TEXT)
    style.configure("TCheckbutton", background=BG_PANEL, foreground=FG_TEXT)
    style.map("TCheckbutton", background=[("active", BG_PANEL)])

    # Soft Colored Tabs
    style.configure(
        "TNotebook",
        background=BG_DARK,
        bordercolor=BORDER_SUBTLE,
        tabmargins=[2, 4, 2, 0],
    )
    style.configure(
        "TNotebook.Tab",
        background="#2e3440",
        foreground=ACCENT_CYAN,
        bordercolor=BORDER_SUBTLE,
        lightcolor="#3b4252",
        darkcolor="#262b36",
        padding=[14, 6],
        font=("Segoe UI", 9, "bold"),
    )
    style.map(
        "TNotebook.Tab",
        background=[
            ("selected", ACCENT_CYAN),
            ("active", ACCENT_BLUE),
        ],
        foreground=[
            ("selected", "#1e222a"),
            ("active", "#eceff4"),
        ],
        lightcolor=[
            ("selected", ACCENT_CYAN),
            ("active", ACCENT_BLUE),
        ],
        darkcolor=[
            ("selected", ACCENT_CYAN),
            ("active", ACCENT_BLUE),
        ],
    )

    style.configure(
        "TEntry",
        fieldbackground=BG_INPUT,
        foreground=ACCENT_CYAN,
        insertcolor=ACCENT_CYAN,
        bordercolor=BORDER_SUBTLE,
    )
    style.configure(
        "TSpinbox",
        background=ACCENT_BLUE,
        fieldbackground=BG_INPUT,
        foreground=ACCENT_AMBER,
        arrowcolor="#eceff4",
        bordercolor=BORDER_SUBTLE,
    )
    style.map(
        "TSpinbox",
        background=[("active", ACCENT_CYAN)],
        arrowcolor=[("active", "#1e222a")],
    )

    # Always-visible soft accent on Combobox dropdown button
    style.configure(
        "TCombobox",
        background=ACCENT_BLUE,
        fieldbackground=BG_INPUT,
        foreground=ACCENT_CYAN,
        arrowcolor="#eceff4",
        selectbackground=ACCENT_BLUE,
        selectforeground="#eceff4",
        bordercolor=BORDER_SUBTLE,
    )
    style.map(
        "TCombobox",
        background=[("readonly", ACCENT_BLUE), ("active", ACCENT_CYAN)],
        fieldbackground=[("readonly", BG_INPUT)],
        foreground=[("readonly", ACCENT_CYAN)],
        arrowcolor=[("readonly", "#eceff4"), ("active", "#1e222a")],
    )

    # Always-visible Sage Green Volume slider thumb (overrides clam 3D bevels)
    style.configure(
        "Horizontal.TScale",
        background=ACCENT_GREEN,
        troughcolor=TROUGH_DARK,
        bordercolor=ACCENT_GREEN,
        lightcolor=ACCENT_GREEN,
        darkcolor=ACCENT_GREEN,
        gripcount=0,
        sliderthickness=18,
    )
    style.map(
        "Horizontal.TScale",
        background=[("!disabled", ACCENT_GREEN), ("active", ACCENT_CYAN)],
        lightcolor=[("!disabled", ACCENT_GREEN), ("active", ACCENT_CYAN)],
        darkcolor=[("!disabled", ACCENT_GREEN), ("active", ACCENT_CYAN)],
        bordercolor=[("!disabled", ACCENT_GREEN), ("active", ACCENT_CYAN)],
    )

    style.configure(
        "Treeview",
        background=ROW_EVEN,
        fieldbackground=ROW_EVEN,
        foreground=FG_TEXT,
        rowheight=24,
        borderwidth=0,
    )
    style.configure(
        "Treeview.Heading",
        background=TROUGH_DARK,
        foreground=ACCENT_CYAN,
        font=("Segoe UI", 9, "bold"),
        relief="flat",
    )
    style.map(
        "Treeview",
        background=[("selected", ROW_SELECT)],
        foreground=[("selected", "#eceff4")],
    )


def _auto_contrast_fg(bg_hex, requested_fg):
    """Ensures crisp dark text on light pastel buttons while honoring custom overrides."""
    light_pastels = {
        ACCENT_GREEN.lower(),
        ACCENT_AMBER.lower(),
        ACCENT_CYAN.lower(),
        ACCENT_PURPLE.lower(),
    }
    if bg_hex.lower() in light_pastels and requested_fg.lower() in ("#ffffff", "white", FG_TEXT.lower(), "#eceff4"):
        return "#1e222a"
    return requested_fg


def color_btn(parent, text, command, bg=ACCENT_BLUE, fg="#eceff4", width=None, state="normal"):
    resolved_fg = _auto_contrast_fg(bg, fg)
    disabled_fg = "#2e3440" if resolved_fg == "#1e222a" else "#e5e9f0"

    opts = {
        "text": text,
        "command": command,
        "bg": bg,
        "fg": resolved_fg,
        "disabledforeground": disabled_fg,
        "activebackground": bg,
        "activeforeground": resolved_fg,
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
