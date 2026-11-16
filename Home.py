import os
import sys
import customtkinter as ctk

from Local_DB import open_local_db_dialog, dispose_engine as dispose_local_engine
from Remote_DB import open_remote_db_dialog, dispose_engine as dispose_remote_engine
from Chat import open_chat_window


# --------------------------------------------------------------------------- #
#  Palette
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

EMOJI_FONT = ("Segoe UI Emoji" if sys.platform.startswith("win")
              else "Apple Color Emoji" if sys.platform == "darwin"
              else "Noto Color Emoji")


# --------------------------------------------------------------------------- #
#  Window
# --------------------------------------------------------------------------- #
ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

root = ctk.CTk(fg_color=BG)
root.title("SQLizer")
root.geometry("1100x720")
root.minsize(900, 640)
root.grid_columnconfigure(0, weight=1)
root.grid_rowconfigure(1, weight=1)


# --------------------------------------------------------------------------- #
#  State
# --------------------------------------------------------------------------- #
attached_db       = {"path": None}
remote_config     = {"config": None}
active_connection = {"type": None}


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #
def _truncate(text, n=30):
    text = str(text)
    return text if len(text) <= n else text[: n - 1] + "…"


def _on_app_close():
    dispose_remote_engine()
    dispose_local_engine()
    root.destroy()


# --------------------------------------------------------------------------- #
#  Callbacks
# --------------------------------------------------------------------------- #
def mode_switch():
    ctk.set_appearance_mode("dark" if dark_switch.get() else "light")


def _refresh_continue_btn():
    if active_connection["type"] in ("local", "remote"):
        continue_btn.configure(state="normal")
    else:
        continue_btn.configure(state="disabled")


def on_continue_click():
    host_type = active_connection["type"]
    if host_type not in ("local", "remote"):
        return

    if host_type == "local":
        db_name = os.path.splitext(os.path.basename(attached_db["path"]))[0]
    else:
        raw_db = remote_config["config"].get("database") or "remote"
        db_name = os.path.splitext(os.path.basename(raw_db))[0] if os.path.sep in raw_db or "/" in raw_db else raw_db

    # 1. Hide the main window
    root.withdraw()

    # 2. Define how to bring it back
    def restore_main():
        root.deiconify()
        root.lift()
        root.focus_force()

    # 3. Open the chat window and give it the back callback
    open_chat_window(root, host_type, db_name, on_back=restore_main)


def on_remote_click():
    root.withdraw()

    dlg = open_remote_db_dialog(
        root,
        on_connect=on_remote_connected,
        initial_config=remote_config["config"],
    )

    root.wait_window(dlg)

    root.deiconify()
    root.lift()
    root.focus_force()


def on_local_click():
    root.withdraw()

    dlg = open_local_db_dialog(
        root,
        on_attach=on_db_attached,
        initial_path=attached_db["path"],
    )

    root.wait_window(dlg)

    root.deiconify()
    root.lift()
    root.focus_force()


def on_remote_connected(config, conn):
    remote_config["config"] = config
    active_connection["type"] = "remote"
    remote_card.configure(border_color=ACCENT)
    remote_btn.configure(text=f"✓  {_truncate(config['database'])}")
    local_card.configure(border_color=BORDER)
    _refresh_continue_btn()


def on_db_attached(path):
    attached_db["path"] = path
    active_connection["type"] = "local"
    local_card.configure(border_color=ACCENT)
    local_btn.configure(
        text=f"✓  {_truncate(os.path.basename(path))}",
        border_color=ACCENT,
        text_color=ACCENT,
    )
    remote_card.configure(border_color=BORDER)
    _refresh_continue_btn()


# --------------------------------------------------------------------------- #
#  Top bar
# --------------------------------------------------------------------------- #
topbar = ctk.CTkFrame(root, fg_color="transparent")
topbar.grid(row=0, column=0, sticky="ew", padx=32, pady=(22, 0))
topbar.grid_columnconfigure(1, weight=1)

brand = ctk.CTkFrame(topbar, fg_color="transparent")
brand.grid(row=0, column=0, sticky="w")

ctk.CTkLabel(brand, text="S", width=34, height=34, corner_radius=10,
             fg_color=ACCENT, text_color="#ffffff",
             font=ctk.CTkFont(size=18, weight="bold")).grid(row=0, column=0)

ctk.CTkLabel(brand, text="SQLizer", text_color=TEXT,
             font=ctk.CTkFont(size=18, weight="bold")).grid(row=0, column=1, padx=(10, 0))

dark_switch = ctk.CTkSwitch(topbar, text="Dark mode", command=mode_switch,
                            progress_color=ACCENT, button_color="#ffffff",
                            text_color=MUTED, font=ctk.CTkFont(size=13))

dark_switch.grid(row=0, column=2, sticky="e")
dark_switch.select()


# --------------------------------------------------------------------------- #
#  Content
# --------------------------------------------------------------------------- #
content = ctk.CTkFrame(root, fg_color="transparent")
content.grid(row=1, column=0, sticky="nsew", padx=32, pady=(0, 28))
content.grid_columnconfigure(0, weight=1)
content.grid_rowconfigure(1, weight=1)

hero = ctk.CTkFrame(content, fg_color="transparent")
hero.grid(row=0, column=0, pady=(44, 36))

ctk.CTkLabel(hero, text="Connect your database",
             text_color=TEXT,
             font=ctk.CTkFont(size=34, weight="bold")).pack()

ctk.CTkLabel(hero, text="Pick a connection method to get started — you can switch at any time.",
             text_color=MUTED,
             font=ctk.CTkFont(size=14)).pack(pady=(10, 0))


# --------------------------------------------------------------------------- #
#  Card factory (returns (card, button) so callers can update on success)
# --------------------------------------------------------------------------- #
def make_card(parent, column, icon, title, subtitle, bullets,
              button_text, primary, command):
    card = ctk.CTkFrame(parent, corner_radius=18, fg_color=SURFACE,
                        border_width=1, border_color=BORDER)
    card.grid(row=0, column=column, sticky="new", padx=(0, 12) if column == 0 else (12, 0))
    card.grid_columnconfigure(0, weight=1)

    pad = 26

    ctk.CTkLabel(card, text=icon, width=52, height=52, corner_radius=14,
                 fg_color=ICON_BG, text_color=ICON_FG,
                 font=ctk.CTkFont(family=EMOJI_FONT, size=22)
                 ).grid(row=0, column=0, sticky="w", padx=pad, pady=(pad, 0))

    ctk.CTkLabel(card, text=title, text_color=TEXT, anchor="w",
                 font=ctk.CTkFont(size=20, weight="bold")
                 ).grid(row=1, column=0, sticky="ew", padx=pad, pady=(18, 0))

    ctk.CTkLabel(card, text=subtitle, text_color=MUTED, anchor="w",
                 justify="left", wraplength=340,
                 font=ctk.CTkFont(size=13)
                 ).grid(row=2, column=0, sticky="ew", padx=pad, pady=(6, 0))

    feats = ctk.CTkFrame(card, fg_color="transparent")
    feats.grid(row=3, column=0, sticky="ew", padx=pad, pady=(18, 0))
    for i, item in enumerate(bullets):
        ctk.CTkLabel(feats, text="•", width=16, text_color=ICON_FG,
                     font=ctk.CTkFont(size=14, weight="bold")
                     ).grid(row=i, column=0, sticky="w", pady=3)
        ctk.CTkLabel(feats, text=item, text_color=TEXT,
                     font=ctk.CTkFont(size=13)
                     ).grid(row=i, column=1, sticky="w", pady=3)

    card.grid_rowconfigure(4, weight=1)

    if primary:
        btn = ctk.CTkButton(card, text=button_text, height=44, corner_radius=12,
                            fg_color=ACCENT, hover_color=ACCENT_HV,
                            text_color="#ffffff",
                            font=ctk.CTkFont(size=14, weight="bold"),
                            command=command)
    else:
        btn = ctk.CTkButton(card, text=button_text, height=44, corner_radius=12,
                            fg_color="transparent", hover_color=GHOST_HV,
                            border_width=1, border_color=BORDER, text_color=TEXT,
                            font=ctk.CTkFont(size=14, weight="bold"),
                            command=command)

    btn.grid(row=5, column=0, sticky="ew", padx=pad, pady=(22, pad))
    return card, btn


# --------------------------------------------------------------------------- #
#  Cards
# --------------------------------------------------------------------------- #
cards = ctk.CTkFrame(content, fg_color="transparent")
cards.grid(row=1, column=0, sticky="new")
cards.grid_columnconfigure((0, 1), weight=1, uniform="card")

remote_card, remote_btn = make_card(
    cards, 0, "🌐", "Remote server",
    "Connect to a SQL database hosted locally or somewhere across the web.",
    ["Hostname and port  ·  auto-filled by driver",
     "Database name",
     "Username and password"],
    "Connect remotely", True, on_remote_click,
)

local_card, local_btn = make_card(
    cards, 1, "📂", "Local file",
    "Open a database file straight from your computer — nothing leaves your machine.",
    ["Supported: .db  ·  .sqlite  ·  .sqlite3",
     "No credentials needed",
     "Instant, offline access"],
    "Choose a file", False, on_local_click,
)

continue_btn = ctk.CTkButton(
    content, text="Continue to workspace  →",
    height=52, corner_radius=12,
    font=ctk.CTkFont(size=15, weight="bold"),
    command=on_continue_click,
    state="disabled",
)
continue_btn.grid(row=2, column=0, sticky="", pady=(32, 10))

ctk.CTkLabel(content, text="SQLizer  ·  local-first, remote-ready",
             text_color=MUTED, font=ctk.CTkFont(size=12)
             ).grid(row=3, column=0, sticky="s", pady=(0, 20))

root.protocol("WM_DELETE_WINDOW", _on_app_close)
root.mainloop()