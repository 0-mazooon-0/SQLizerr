import json
import re
import sys
import threading
import traceback
from uuid import uuid4
import customtkinter as ctk
from sqlalchemy import text, inspect
from Remote_DB import get_engine as get_remote_engine
from Local_DB import get_engine as get_local_engine
from Agent import (
    get_schema_metadata,
    set_active_database,
    stream_agent,
    DATABASE_AGENT,
)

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

EMOJI_FONT = ("Segoe UI Emoji" if sys.platform.startswith("win")
              else "Apple Color Emoji" if sys.platform == "darwin"
              else "Noto Color Emoji")

INSPECTOR = None
METADATA_SCHEMA = None


def _extract_text(content) -> str:
    if isinstance(content, str):
        text_val = content
    elif isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        text_val = "".join(parts)
    else:
        text_val = str(content)
    return _format_markdown_content(text_val)


def _format_markdown_content(raw: str) -> str:
    if not raw:
        return ""

    # 1. Replace HTML <br> tags with newlines
    cleaned = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)

    # 2. Format markdown tables into clean rows
    lines = cleaned.split("\n")
    formatted_lines = []
    in_table = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            parts = [p.strip() for p in stripped.split("|")[1:-1]]
            if all(re.match(r"^:?-+:?$", p) for p in parts if p):
                continue
            if not in_table:
                in_table = True
                formatted_lines.append("  • " + " | ".join(parts))
                formatted_lines.append("-" * 40)
            else:
                formatted_lines.append("  • " + " | ".join(parts))
        else:
            if in_table:
                in_table = False
                formatted_lines.append("")
            formatted_lines.append(line)

    text_body = "\n".join(formatted_lines)

    # 3. Clean up bold and italic markdown markers for plain text display
    text_body = re.sub(r"\*\*(.*?)\*\*", r"\1", text_body)
    text_body = re.sub(r"\*(.*?)\*", r"\1", text_body)
    text_body = re.sub(r"__(.*?)__", r"\1", text_body)
    text_body = re.sub(r"_(.*?)_", r"\1", text_body)

    return text_body.strip()


def open_chat_window(parent, host_type, db_name=None, on_back=None):
    display_db = db_name or "Database"
    session_config = {
        "configurable": {
            "thread_id": f"{host_type}:{display_db}:{uuid4().hex[:8]}"
        }
    }

    win = ctk.CTkToplevel(parent)
    win.title(f"SQLizer  ·  Chat ({display_db})")
    win.geometry("1100x720")
    win.minsize(600, 500)
    win.configure(fg_color=BG)
    win.grid_columnconfigure(0, weight=1)
    win.grid_rowconfigure(1, weight=1)

    # ----------------------------------------------------------------------- #
    #  Top Bar
    # ----------------------------------------------------------------------- #
    topbar = ctk.CTkFrame(win, fg_color="transparent", height=60)
    topbar.grid(row=0, column=0, sticky="ew", padx=24, pady=(16, 0))
    topbar.grid_columnconfigure(1, weight=1)
    topbar.grid_propagate(False)

    # Left side: Back Button + Title
    left_box = ctk.CTkFrame(topbar, fg_color="transparent")
    left_box.grid(row=0, column=0, sticky="w")

    def go_back():
        if on_back:
            on_back()
        win.destroy()

    ctk.CTkButton(
        left_box, text="←", width=32, height=32, corner_radius=8,
        fg_color="transparent", hover_color=GHOST_HV,
        text_color=TEXT, font=ctk.CTkFont(size=18, weight="bold"),
        command=go_back,
    ).pack(side="left", padx=(0, 10))

    ctk.CTkLabel(left_box, text="SQLizer Agent", text_color=TEXT,
                 font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")

    # Connection status badge (Right side)
    status_badge = ctk.CTkFrame(topbar, fg_color=SURFACE, corner_radius=12,
                                border_width=1, border_color=BORDER)
    status_badge.grid(row=0, column=2, sticky="e")
    ctk.CTkLabel(status_badge, text=f"🟢  {display_db}", text_color=MUTED,
                 font=ctk.CTkFont(size=12)).pack(padx=12, pady=4)

    # ----------------------------------------------------------------------- #
    #  Chat History Area (Scrollable)
    # ----------------------------------------------------------------------- #
    chat_area = ctk.CTkScrollableFrame(win, fg_color="transparent")
    chat_area.grid(row=1, column=0, sticky="nsew", padx=24, pady=20)
    chat_area.grid_columnconfigure(0, weight=1)

    # Initial placeholder message from the AI
    welcome = ctk.CTkFrame(chat_area, fg_color=SURFACE, corner_radius=16,
                           border_width=1, border_color=BORDER)
    welcome.grid(row=0, column=0, sticky="w", pady=10)

    ctk.CTkLabel(welcome, text="👋", font=ctk.CTkFont(family=EMOJI_FONT, size=24)).pack(
        side="left", padx=(16, 10), pady=16
    )
    status_label = ctk.CTkLabel(
        welcome,
        text="Connecting to database and extracting schema…",
        text_color=TEXT,
        font=ctk.CTkFont(size=14),
    )
    status_label.pack(side="left", padx=(0, 16), pady=16)

    # ----------------------------------------------------------------------- #
    #  Conversation thread (messages are read from the agent's thread)
    # ----------------------------------------------------------------------- #
    next_row = [1]  # row 0 is the welcome card
    bubble_labels = []

    def _current_wraplength():
        width = win.winfo_width()
        if width <= 1:
            return 560
        return max(320, min(720, width - 220))

    def _on_resize(event=None):
        wrap = _current_wraplength()
        for lbl in bubble_labels:
            if lbl.winfo_exists():
                lbl.configure(wraplength=wrap)

    win.bind("<Configure>", _on_resize)

    def _scroll_to_bottom():
        win.update_idletasks()
        try:
            chat_area._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def add_message(role, content, return_label=False):
        """Draw one bubble. role is 'user' or 'assistant'."""
        is_user = role == "user"
        formatted_content = content if is_user else _format_markdown_content(str(content))
        bubble = ctk.CTkFrame(
            chat_area, corner_radius=16,
            fg_color=ACCENT if is_user else SURFACE,
            border_width=0 if is_user else 1, border_color=BORDER,
        )
        bubble.grid(row=next_row[0], column=0,
                    sticky="e" if is_user else "w",
                    padx=(80, 0) if is_user else (0, 80), pady=6)
        next_row[0] += 1
        lbl = ctk.CTkLabel(
            bubble, text=formatted_content, wraplength=_current_wraplength(), justify="left", anchor="w",
            text_color="#ffffff" if is_user else TEXT,
            font=ctk.CTkFont(size=14),
        )
        lbl.pack(padx=16, pady=12)
        bubble_labels.append(lbl)
        _scroll_to_bottom()
        return (bubble, lbl) if return_label else bubble

    def _thread_messages():
        return DATABASE_AGENT.get_state(session_config).values.get("messages", [])

    def _visible(msg):
        """(role, text) for human / AI messages that have text, else None."""
        if msg.type not in ("human", "ai"):
            return None
        text_val = _extract_text(msg.content).strip()
        if not text_val:
            return None
        return ("user" if msg.type == "human" else "assistant"), text_val

    # ----------------------------------------------------------------------- #
    #  Input Area (Bottom)
    # ----------------------------------------------------------------------- #
    input_container = ctk.CTkFrame(win, fg_color="transparent")
    input_container.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 24))
    input_container.grid_columnconfigure(0, weight=1)

    # The rounded pill wrapping the textbox and button
    pill = ctk.CTkFrame(input_container, fg_color=SURFACE, corner_radius=24, width=30,
                        border_width=1, border_color=BORDER)
    pill.grid(row=0, column=0, sticky="ew")
    pill.grid_columnconfigure(0, weight=1)

    # Textbox (transparent so it blends into the pill)
    msg_box = ctk.CTkTextbox(
        pill, height=48,
        fg_color="transparent", text_color=TEXT,
        font=ctk.CTkFont(size=14),
        wrap="word",
    )
    msg_box.grid(row=0, column=0, sticky="ew", padx=(20, 10), pady=12)

    busy = [True]  # locked until initial DB/schema setup finishes
    schema_injected = [False]

    def send_message(event=None):
        if busy[0]:
            return
        user_text = msg_box.get("1.0", "end-1c").strip()
        if not user_text:
            return

        # Clear the box and reset focus
        msg_box.delete("1.0", "end")
        _resize_textbox()
        msg_box.focus_set()

        # Show the user's message right away + a live streaming bubble for the reply
        add_message("user", user_text)
        stream_bubble, stream_label = add_message("assistant", "Thinking…", return_label=True)
        streamed_chunks: list[str] = []
        busy[0] = True
        send_btn.configure(state="disabled")

        def update_stream_ui(piece: str):
            if not stream_label.winfo_exists():
                return
            streamed_chunks.append(piece)
            stream_label.configure(text="".join(streamed_chunks))
            _scroll_to_bottom()

        def update_status_ui(status_text: str):
            if not stream_label.winfo_exists() or streamed_chunks:
                return
            stream_label.configure(text=status_text)

        def finish(error_msg: str | None = None):
            if stream_label.winfo_exists():
                if error_msg:
                    stream_label.configure(text=error_msg)
                else:
                    final_raw = "".join(streamed_chunks).strip()
                    if not final_raw:
                        # Fallback to thread state if chunks were consolidated
                        for m in reversed(_thread_messages()):
                            shown = _visible(m)
                            if shown and shown[0] == "assistant":
                                final_raw = shown[1]
                                break
                    formatted = _format_markdown_content(final_raw) if final_raw else "(no reply)"
                    stream_label.configure(text=formatted)
            _scroll_to_bottom()
            busy[0] = False
            send_btn.configure(state="normal")

        # The agent stream blocks on network/DB I/O, so it runs in a background thread
        def work():
            try:
                input_messages = []
                if not schema_injected[0] and METADATA_SCHEMA:
                    schema_json = json.dumps(METADATA_SCHEMA, default=str)
                    input_messages.append(
                        {
                            "role": "system",
                            "content": f"Connected database `{display_db}` schema:\n{schema_json}",
                        }
                    )
                    schema_injected[0] = True

                input_messages.append({"role": "user", "content": user_text})

                for event_type, payload in stream_agent(
                    input_messages,
                    config=session_config,
                    schema_metadata=METADATA_SCHEMA,
                    db_name=display_db,
                ):
                    if not win.winfo_exists():
                        return
                    if event_type == "status":
                        win.after(0, lambda s=payload: update_status_ui(s))
                    elif event_type == "text":
                        win.after(0, lambda t=payload: update_stream_ui(t))

                if win.winfo_exists():
                    win.after(0, lambda: finish(None))
            except Exception as err:
                if win.winfo_exists():
                    win.after(0, lambda e=err: finish(f"Error: {e}"))

        threading.Thread(target=work, daemon=True).start()

    send_btn = ctk.CTkButton(
        pill, text="↑", width=36, height=36, corner_radius=18,
        fg_color=ACCENT, hover_color=ACCENT_HV,
        text_color="#ffffff", font=ctk.CTkFont(size=18, weight="bold"),
        state="disabled",
        command=send_message,
    )
    send_btn.grid(row=0, column=1, sticky="e", padx=(0, 8), pady=8)

    # ----------------------------------------------------------------------- #
    #  Database initialization in background thread
    # ----------------------------------------------------------------------- #
    def _init_database():
        global INSPECTOR, METADATA_SCHEMA
        try:
            engine = get_remote_engine() if host_type == "remote" else get_local_engine()
            if engine is None:
                raise RuntimeError("No active database engine found.")

            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))

            inspector = inspect(engine)
            _, metadata_schema = get_schema_metadata(
                inspector, engine, None, return_raw_schema=True
            )
            INSPECTOR = inspector
            METADATA_SCHEMA = metadata_schema
            set_active_database(engine, db_name=display_db, schema_metadata=metadata_schema)

            table_count = len(metadata_schema.get("tables", {}))

            def _ready():
                status_label.configure(
                    text=f"Schema extracted ({table_count} table{'s' if table_count != 1 else ''}) and agent ready !!!"
                )
                busy[0] = False
                send_btn.configure(state="normal")

            if win.winfo_exists():
                win.after(0, _ready)
        except Exception as err:
            traceback.print_exc()

            def _failed(e=err):
                status_label.configure(text=f"Database setup error: {e}")

            if win.winfo_exists():
                win.after(0, _failed)

    threading.Thread(target=_init_database, daemon=True).start()

    # ----------------------------------------------------------------------- #
    #  Auto-resize logic for the textbox
    # ----------------------------------------------------------------------- #
    def _resize_textbox(event=None):
        lines = int(msg_box.index("end-1c").split(".")[0])
        new_height = 48 + max(0, lines - 1) * 22
        msg_box.configure(height=min(new_height, 150))

    msg_box.bind("<KeyRelease>", _resize_textbox)

    # Handle Enter vs Shift+Enter
    def _on_enter(event):
        if event.state & 0x0001:  # Shift is held
            return  # Allow default newline behavior
        send_message()
        return "break"  # Prevent default newline

    msg_box.bind("<Return>", _on_enter)

    win.protocol("WM_DELETE_WINDOW", go_back)

    win.after(100, msg_box.focus_set)
    return win