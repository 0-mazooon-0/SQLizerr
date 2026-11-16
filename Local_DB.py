import os
import sys
from tkinter import filedialog, messagebox
from Database import create_db
import customtkinter as ctk


# --------------------------------------------------------------------------- #
#  Shared palette — kept in sync with Home.py
# --------------------------------------------------------------------------- #
BG        = ("#f5f7fb", "#0e1015")
SURFACE   = ("#ffffff", "#161a22")
BORDER    = ("#e4e8f0", "#242b38")
TEXT      = ("#0f172a", "#f1f5f9")
MUTED     = ("#64748b", "#94a3b8")
ACCENT    = ("#2563eb", "#3b82f6")
ACCENT_HV = ("#1d4ed8", "#2563eb")
ICON_BG   = ("#e8efff", "#1b2740")
ICON_FG   = ("#2563eb", "#93c5fd")
GHOST_HV  = ("#eef2f8", "#1c222d")
DANGER    = ("#dc2626", "#ef4444")

EMOJI_FONT = ("Segoe UI Emoji" if sys.platform.startswith("win")
              else "Apple Color Emoji" if sys.platform == "darwin"
              else "Noto Color Emoji")

VALID_EXT = (".db", ".sqlite", ".sqlite3")
ENGINE = None


def get_engine():
    return ENGINE


def dispose_engine():
    global ENGINE
    if ENGINE is not None:
        try:
            ENGINE.dispose()
        except Exception:
            pass
        ENGINE = None


def _human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


# --------------------------------------------------------------------------- #
#  Dialog
# --------------------------------------------------------------------------- #
def open_local_db_dialog(parent, on_attach=None, initial_path=None):
    """
    on_attach(path)  -> called when the user confirms a file (Connect).
    initial_path     -> pre-fill with an already-attached file, if any.
    """
    dlg = ctk.CTkToplevel(parent)
    dlg.withdraw()
    dlg.title("Attach a local database")
    dlg.configure(fg_color=BG)
    dlg.resizable(False, False)
    dlg.transient(parent)
    dlg.grid_columnconfigure(0, weight=1)

    state = {"path": None}

    # ---- header ----------------------------------------------------------
    header = ctk.CTkFrame(dlg, fg_color="transparent")
    header.grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 0))
    header.grid_columnconfigure(1, weight=1)

    ctk.CTkLabel(header, text="📂", width=44, height=44, corner_radius=12,
                 fg_color=ICON_BG, text_color=ICON_FG,
                 font=ctk.CTkFont(family=EMOJI_FONT, size=20)
                 ).grid(row=0, column=0, sticky="w")

    title_box = ctk.CTkFrame(header, fg_color="transparent")
    title_box.grid(row=0, column=1, sticky="w", padx=(14, 0))
    ctk.CTkLabel(title_box, text="Attach a local database", text_color=TEXT,
                 font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="w")
    ctk.CTkLabel(title_box, text="Choose a file to open — it stays on your machine.",
                 text_color=MUTED, font=ctk.CTkFont(size=12)).pack(anchor="w", pady=(2, 0))

    ctk.CTkButton(header, text="✕", width=32, height=32, corner_radius=8,
                  fg_color="transparent", hover_color=GHOST_HV,
                  text_color=MUTED, font=ctk.CTkFont(size=14),
                  command=dlg.destroy).grid(row=0, column=2, sticky="ne")

    # ---- drop zone (holds either the prompt or the attachment card) ------
    drop = ctk.CTkFrame(dlg, fg_color=SURFACE, corner_radius=16,
                        border_width=2, border_color=BORDER, height=220)
    drop.grid(row=1, column=0, sticky="ew", padx=24, pady=(22, 0))
    drop.pack_propagate(False)

    # --- empty state ---
    prompt_frame = ctk.CTkFrame(drop, fg_color="transparent")
    prompt_frame.pack(expand=True)

    ctk.CTkLabel(prompt_frame, text="↑", width=56, height=56, corner_radius=14,
                 fg_color=ICON_BG, text_color=ICON_FG,
                 font=ctk.CTkFont(size=26, weight="bold")).pack()

    ctk.CTkLabel(prompt_frame, text="Click to browse for a file",
                 text_color=TEXT,
                 font=ctk.CTkFont(size=15, weight="bold")).pack(pady=(14, 0))

    ctk.CTkLabel(prompt_frame, text=".db   ·   .sqlite   ·   .sqlite3",
                 text_color=MUTED, font=ctk.CTkFont(size=12)).pack(pady=(4, 0))

    # --- attached state ---
    attached_frame = ctk.CTkFrame(drop, fg_color="transparent")

    file_icon = ctk.CTkLabel(attached_frame, text="🗄", width=52, height=52,
                             corner_radius=14, fg_color=ICON_BG, text_color=ICON_FG,
                             font=ctk.CTkFont(family=EMOJI_FONT, size=22))
    file_icon.grid(row=0, column=0, rowspan=2, padx=(0, 14))

    file_name = ctk.CTkLabel(attached_frame, text="", text_color=TEXT, anchor="w",
                             wraplength=320, justify="left",
                             font=ctk.CTkFont(size=14, weight="bold"))
    file_name.grid(row=0, column=1, sticky="w")

    file_size = ctk.CTkLabel(attached_frame, text="", text_color=MUTED, anchor="w",
                             font=ctk.CTkFont(size=12))
    file_size.grid(row=1, column=1, sticky="w", pady=(2, 0))

    def remove_file():
        state["path"] = None
        attached_frame.pack_forget()
        prompt_frame.pack(expand=True)
        drop.configure(border_color=BORDER)
        connect_btn.configure(state="disabled")

    ctk.CTkButton(attached_frame, text="Remove", height=30, width=80, corner_radius=8,
                  fg_color="transparent", hover_color=GHOST_HV,
                  border_width=1, border_color=BORDER, text_color=DANGER,
                  font=ctk.CTkFont(size=12, weight="bold"),
                  command=remove_file).grid(row=0, column=2, rowspan=2, padx=(14, 0))

    # ---- footer ----------------------------------------------------------
    footer = ctk.CTkFrame(dlg, fg_color="transparent")
    footer.grid(row=2, column=0, sticky="ew", padx=24, pady=(20, 22))
    footer.grid_columnconfigure(0, weight=1)

    def connect():
        global ENGINE
        if not state["path"]:
            return

        try:
            new_engine = create_db(
                {"dialect": "sqlite", "filepath": state["path"], "driver": ""},
                host_type="local",
            )
            dispose_engine()
            ENGINE = new_engine
        except Exception as err:
            messagebox.showerror(
                "Connection failed",
                f"Could not open local database:\n{err}",
                parent=dlg,
            )
            return

        if on_attach:
            on_attach(state["path"])
        dlg.destroy()

    ctk.CTkButton(footer, text="Cancel", height=44, corner_radius=12,
                  fg_color="transparent", hover_color=GHOST_HV,
                  border_width=1, border_color=BORDER, text_color=TEXT,
                  font=ctk.CTkFont(size=14, weight="bold"),
                  command=dlg.destroy).grid(row=0, column=1, padx=(0, 10))

    connect_btn = ctk.CTkButton(footer, text="Connect", height=44, corner_radius=12,
                                fg_color=ACCENT, hover_color=ACCENT_HV,
                                text_color="#ffffff",
                                font=ctk.CTkFont(size=14, weight="bold"),
                                state="disabled", command=connect)
    connect_btn.grid(row=0, column=2)

    # ---- behaviour -------------------------------------------------------
    def set_file(path: str):
        state["path"] = path
        file_name.configure(text=os.path.basename(path))
        try:
            file_size.configure(text=f"{_human_size(os.path.getsize(path))}  ·  {path}")
        except OSError:
            file_size.configure(text=path)

        prompt_frame.pack_forget()
        attached_frame.pack(expand=True)
        drop.configure(border_color=ACCENT)
        connect_btn.configure(state="normal")

    def browse():
        path = filedialog.askopenfilename(
            parent=dlg,
            title="Select a database file",
            filetypes=[("Database files", "*.db *.sqlite *.sqlite3"),
                       ("All files", "*.*")],
        )
        if not path:
            return
        if os.path.splitext(path)[1].lower() not in VALID_EXT:
            messagebox.showwarning("Unsupported file",
                                   "Please choose a .db, .sqlite or .sqlite3 file.",
                                   parent=dlg)
            return
        set_file(path)

    def wire(widget):
        widget.bind("<Button-1>", lambda _e: browse())
        try:
            widget.configure(cursor="hand2")
        except Exception:
            pass
        for child in widget.winfo_children():
            wire(child)

    wire(prompt_frame)
    drop.bind("<Button-1>", lambda _e: browse())

    dlg.bind("<Escape>", lambda _e: dlg.destroy())

    if initial_path and os.path.isfile(initial_path):
        set_file(initial_path)

    # ---- show ------------------------------------------------------------
    w, h = 600, 400
    parent.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
    dlg.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
    dlg.deiconify()
    dlg.grab_set()

    return dlg