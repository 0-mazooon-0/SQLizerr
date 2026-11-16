import sys
import threading
import customtkinter as ctk
from Database import create_db


# --------------------------------------------------------------------------- #
#  Palette — kept in sync with Home.py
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


# --------------------------------------------------------------------------- #
#  Driver list + port defaults (synchronous SQLAlchemy drivers only)
# --------------------------------------------------------------------------- #
NATIVE_DIALECTS = [
    # PostgreSQL
    "postgresql+psycopg2",
    "postgresql+psycopg",
    "postgresql+pg8000",
    # MySQL & MariaDB
    "mysql+mysqlclient",
    "mysql+pymysql",
    "mysql+connector",
    # SQLite
    "sqlite",
    "sqlite+pysqlite",
    "sqlite+pysqlcipher",
    # Microsoft SQL Server
    "mssql+pyodbc",
    "mssql+pymssql",
    "mssql+pytds",
    # Oracle
    "oracle+oracledb",
    "oracle+cx_oracle",
]

DEFAULT_PORTS = {
    "postgresql": "5432",
    "mysql":      "3306",
    "mssql":      "1433",
    "oracle":     "1521",
    "sqlite":     "",
}

DEFAULT_DIALECT = "mysql+pymysql"

ENGINE = None


def _base(dialect: str) -> str:
    return dialect.split("+", 1)[0]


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


# --------------------------------------------------------------------------- #
#  Field helper
# --------------------------------------------------------------------------- #
def _field(parent, label_text, placeholder="", show=None):
    wrapper = ctk.CTkFrame(parent, fg_color="transparent")
    ctk.CTkLabel(wrapper, text=label_text, text_color=MUTED, anchor="w",
                 font=ctk.CTkFont(size=12, weight="bold")).pack(fill="x")

    entry = ctk.CTkEntry(wrapper, height=40, corner_radius=10,
                         placeholder_text=placeholder,
                         fg_color=BG, border_color=BORDER, border_width=1,
                         text_color=TEXT, font=ctk.CTkFont(size=13))
    if show is not None:
        entry.configure(show=show)
    entry.pack(fill="x", pady=(6, 0))

    error = ctk.CTkLabel(wrapper, text="", text_color=DANGER, anchor="w",
                         font=ctk.CTkFont(size=11), height=16)
    error.pack(fill="x", pady=(3, 0))
    return wrapper, entry, error


# --------------------------------------------------------------------------- #
#  Dialog
# --------------------------------------------------------------------------- #
def open_remote_db_dialog(parent, on_connect=None, initial_config=None):
    dlg = ctk.CTkToplevel(parent)
    dlg.withdraw()
    dlg.title("Connect to a remote database")
    dlg.configure(fg_color=BG)
    dlg.resizable(False, False)
    dlg.transient(parent)
    dlg.grid_columnconfigure(0, weight=1)

    # ---- header ----------------------------------------------------------
    header = ctk.CTkFrame(dlg, fg_color="transparent")
    header.grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 0))
    header.grid_columnconfigure(1, weight=1)

    ctk.CTkLabel(header, text="🌐", width=44, height=44, corner_radius=12,
                 fg_color=ICON_BG, text_color=ICON_FG,
                 font=ctk.CTkFont(family=EMOJI_FONT, size=20)
                 ).grid(row=0, column=0, sticky="w")

    title_box = ctk.CTkFrame(header, fg_color="transparent")
    title_box.grid(row=0, column=1, sticky="w", padx=(14, 0))
    ctk.CTkLabel(title_box, text="Connect to a remote database", text_color=TEXT,
                 font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="w")
    ctk.CTkLabel(title_box, text="Pick your driver, then fill in the connection details.",
                 text_color=MUTED, font=ctk.CTkFont(size=12)).pack(anchor="w", pady=(2, 0))

    ctk.CTkButton(header, text="✕", width=32, height=32, corner_radius=8,
                  fg_color="transparent", hover_color=GHOST_HV,
                  text_color=MUTED, font=ctk.CTkFont(size=14),
                  command=dlg.destroy).grid(row=0, column=2, sticky="ne")

    # ---- form ------------------------------------------------------------
    form = ctk.CTkFrame(dlg, fg_color=SURFACE, corner_radius=16,
                        border_width=1, border_color=BORDER)
    form.grid(row=1, column=0, sticky="ew", padx=24, pady=(20, 0))
    form.grid_columnconfigure(0, weight=1)

    # --- row 0: driver dropdown ---
    dialect_w = ctk.CTkFrame(form, fg_color="transparent")
    dialect_w.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 0))

    ctk.CTkLabel(dialect_w, text="Driver / dialect", text_color=MUTED, anchor="w",
                 font=ctk.CTkFont(size=12, weight="bold")).pack(fill="x")

    dialect_menu = ctk.CTkOptionMenu(
        dialect_w,
        values=NATIVE_DIALECTS,
        height=40, corner_radius=10,
        fg_color=BG,
        button_color=SURFACE, button_hover_color=GHOST_HV,
        dropdown_fg_color=SURFACE, dropdown_hover_color=GHOST_HV,
        dropdown_text_color=TEXT,
        text_color=TEXT,
        font=ctk.CTkFont(size=13),
        dropdown_font=ctk.CTkFont(size=13),
    )
    dialect_menu.pack(fill="x", pady=(6, 0))

    # --- row 1: hostname + port ---
    row1 = ctk.CTkFrame(form, fg_color="transparent")
    row1.grid(row=1, column=0, sticky="ew", padx=20, pady=(16, 0))
    row1.grid_columnconfigure(0, weight=3)
    row1.grid_columnconfigure(1, weight=1)

    host_w, host_e, host_err = _field(row1, "Hostname", "db.example.com")
    host_w.grid(row=0, column=0, sticky="ew", padx=(0, 10))

    port_w, port_e, port_err = _field(row1, "Port", "")
    port_w.grid(row=0, column=1, sticky="ew")

    # --- row 2: database ---
    db_w, db_e, db_err = _field(form, "Database name", "my_database")
    db_w.grid(row=2, column=0, sticky="ew", padx=20, pady=(16, 0))

    # --- row 3: username + password ---
    row3 = ctk.CTkFrame(form, fg_color="transparent")
    row3.grid(row=3, column=0, sticky="ew", padx=20, pady=(16, 20))
    row3.grid_columnconfigure(0, weight=1)
    row3.grid_columnconfigure(1, weight=1)

    user_w, user_e, user_err = _field(row3, "Username", "root")
    user_w.grid(row=0, column=0, sticky="ew", padx=(0, 10))

    pass_w, pass_e, pass_err = _field(row3, "Password", "Enter password", show="•")
    pass_w.grid(row=0, column=1, sticky="ew")

    # ---- error banner + footer ------------------------------------------
    error_label = ctk.CTkLabel(dlg, text="", text_color=DANGER, anchor="w",
                               font=ctk.CTkFont(size=12), height=18, wraplength=580)
    error_label.grid(row=2, column=0, sticky="ew", padx=26, pady=(8, 0))

    footer = ctk.CTkFrame(dlg, fg_color="transparent")
    footer.grid(row=3, column=0, sticky="ew", padx=24, pady=(12, 22))
    footer.grid_columnconfigure(0, weight=1)

    # ---- dialect change behaviour ---------------------------------------
    _last_port = {"value": DEFAULT_PORTS[_base(DEFAULT_DIALECT)]}

    def on_dialect_change(choice: str):
        base = _base(choice)
        new_default = DEFAULT_PORTS.get(base, "")
        current = port_e.get().strip()

        if current == "" or current == _last_port["value"]:
            port_e.delete(0, "end")
            if new_default:
                port_e.insert(0, new_default)
        _last_port["value"] = new_default or _last_port["value"]

        is_sqlite = base == "sqlite"
        state = "disabled" if is_sqlite else "normal"
        for e in (host_e, port_e, user_e, pass_e):
            e.configure(state=state)
        db_e.configure(
            placeholder_text="Path to .db file or :memory:" if is_sqlite else "my_database"
        )
        for er in (host_err, port_err, db_err, user_err, pass_err):
            er.configure(text="")
        error_label.configure(text="")

    dialect_menu.configure(command=on_dialect_change)

    # ---- validation -----------------------------------------------------
    def validate():
        for e in (host_e, port_e, db_e, user_e, pass_e):
            e.configure(border_color=BORDER)
        for er in (host_err, port_err, db_err, user_err, pass_err):
            er.configure(text="")
        error_label.configure(text="")
        first_invalid = None

        def mark(entry, error, msg):
            nonlocal first_invalid
            error.configure(text=msg)
            entry.configure(border_color=DANGER)
            if first_invalid is None:
                first_invalid = entry

        is_sqlite = _base(dialect_menu.get()) == "sqlite"

        if not is_sqlite and not host_e.get().strip():
            mark(host_e, host_err, "Required")

        if not is_sqlite:
            p = port_e.get().strip()
            if not p:
                mark(port_e, port_err, "Required")
            elif not p.isdigit() or not (1 <= int(p) <= 65535):
                mark(port_e, port_err, "Must be 1–65535")

        if not is_sqlite and not db_e.get().strip():
            mark(db_e, db_err, "Required")

        if not is_sqlite and not user_e.get().strip():
            mark(user_e, user_err, "Required")

        if first_invalid is not None:
            first_invalid.focus_set()
            return False
        return True

    def _safe_dispose(conn):
        try:
            target = conn[0] if isinstance(conn, tuple) else conn
            if target is None or not hasattr(target, "dispose"):
                return
            import inspect as _i
            result = target.dispose()
            if _i.iscoroutine(result):
                result.close()
        except Exception:
            pass

    # ---- connect --------------------------------------------------------
    def connect():
        if not validate():
            return

        dialect = dialect_menu.get()
        base = _base(dialect)
        is_sqlite = base == "sqlite"

        db_name = db_e.get().strip()
        if is_sqlite and not db_name:
            db_name = ":memory:"

        config = {
            "dialect":  dialect,
            "host":     "" if is_sqlite else host_e.get().strip(),
            "port":     "" if is_sqlite else port_e.get().strip(),
            "database": db_name,
            "username": "" if is_sqlite else user_e.get().strip(),
            "password": "" if is_sqlite else pass_e.get(),
        }

        connect_btn.configure(state="disabled", text="Connecting…")
        cancel_btn.configure(state="disabled")
        error_label.configure(text="")

        def work(cfg):
            return create_db(cfg, "remote")

        def done(result):
            global ENGINE
            _safe_dispose(ENGINE)
            ENGINE = result

            ok = True
            if on_connect:
                try:
                    ok = on_connect(config, ENGINE)
                except Exception as exc:
                    _safe_dispose(ENGINE)
                    ENGINE = None
                    return fail(exc)

            if ok is False:
                _safe_dispose(ENGINE)
                ENGINE = None
                connect_btn.configure(state="normal", text="Connect")
                cancel_btn.configure(state="normal")
                return
            dlg.destroy()

        def fail(exc):
            connect_btn.configure(state="normal", text="Connect")
            cancel_btn.configure(state="normal")
            error_label.configure(text=str(exc) or "Connection failed.")

        def _bg():
            try:
                result = work(config)
            except Exception as exc:
                if dlg.winfo_exists():
                    dlg.after(0, lambda e=exc: fail(e))
            else:
                if dlg.winfo_exists():
                    dlg.after(0, lambda: done(result))

        threading.Thread(target=_bg, daemon=True).start()

    cancel_btn = ctk.CTkButton(footer, text="Cancel", height=44, corner_radius=12,
                               fg_color="transparent", hover_color=GHOST_HV,
                               border_width=1, border_color=BORDER, text_color=TEXT,
                               font=ctk.CTkFont(size=14, weight="bold"),
                               command=dlg.destroy)
    cancel_btn.grid(row=0, column=1, padx=(0, 10))

    connect_btn = ctk.CTkButton(footer, text="Connect", height=44, corner_radius=12,
                                fg_color=ACCENT, hover_color=ACCENT_HV,
                                text_color="#ffffff",
                                font=ctk.CTkFont(size=14, weight="bold"),
                                command=connect)
    connect_btn.grid(row=0, column=2)

    # ---- pre-fill --------------------------------------------------------
    if initial_config:
        initial_dialect = initial_config.get("dialect", DEFAULT_DIALECT)
        dialect_menu.set(initial_dialect)
        on_dialect_change(initial_dialect)
        if initial_config.get("port"):
            port_e.delete(0, "end")
            port_e.insert(0, str(initial_config["port"]))
        if initial_config.get("host"):
            host_e.insert(0, initial_config["host"])
        if initial_config.get("database"):
            db_e.insert(0, initial_config["database"])
        if initial_config.get("username"):
            user_e.insert(0, initial_config["username"])
        if initial_config.get("password"):
            pass_e.insert(0, initial_config["password"])
    else:
        dialect_menu.set(DEFAULT_DIALECT)
        on_dialect_change(DEFAULT_DIALECT)

    # ---- bindings --------------------------------------------------------
    dlg.bind("<Escape>", lambda _e: dlg.destroy())
    for entry in (host_e, port_e, db_e, user_e, pass_e):
        entry.bind("<Return>", lambda _e: connect())

    # ---- show ------------------------------------------------------------
    w, h = 640, 700
    parent.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
    dlg.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
    dlg.deiconify()
    dlg.grab_set()

    return dlg