from __future__ import annotations

import datetime
import json
import os
import threading
import tkinter as tk
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
CREDS_PATH = os.path.join(BASE_DIR, "credentials.json")
TOKEN_PATH = os.path.join(BASE_DIR, "token.json")
STATE_PATH = os.path.join(BASE_DIR, "checked_state.json")


def load_config() -> dict:
    defaults = {
        "calendar_id": "primary",
        "timezone": "Asia/Taipei",
        "refresh_minutes": 15,
        "always_on_top": False,
        "width": 320,
        "height": 400,
        "pos_x": 1200,
        "pos_y": 120,
        "bg_color": "#FFF59D",
        "header_color": "#FBC02D",
        "text_color": "#212121",
        "done_color": "#757575",
        "font_family": "Noto Sans CJK TC",
    }
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            defaults.update(json.load(f))
    return defaults


def save_config(cfg: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def load_checked_state() -> dict:
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_checked_state(state: dict) -> None:
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def fetch_today_events(calendar_id: str, tz_name: str) -> list[dict]:
    creds = None
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDS_PATH):
                raise FileNotFoundError("找不到 credentials.json，請先至 Google Cloud Console 下載。")
            flow = InstalledAppFlow.from_client_secrets_file(CREDS_PATH, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_PATH, "w", encoding="utf-8") as f:
            f.write(creds.to_json())

    service = build("calendar", "v3", credentials=creds)

    tz = ZoneInfo(tz_name)
    now_local = datetime.datetime.now(tz)
    start_of_day = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    end_of_day = start_of_day + datetime.timedelta(days=1)

    events_result = (
        service.events()
        .list(
            calendarId=calendar_id,
            timeMin=start_of_day.isoformat(),
            timeMax=end_of_day.isoformat(),
            singleEvents=True,
            orderBy="startTime",
        )
        .execute()
    )

    items = events_result.get("items", [])
    parsed: list[dict] = []
    date_prefix = start_of_day.strftime("%Y-%m-%d")

    for ev in items:
        summary = ev.get("summary", "(無標題)")
        start = ev.get("start", {})
        end = ev.get("end", {})

        if "date" in start:
            time_label = "全天"
            sort_key = (0, "00:00", summary)
        else:
            start_dt = datetime.datetime.fromisoformat(start["dateTime"]).astimezone(tz)
            end_dt = datetime.datetime.fromisoformat(end["dateTime"]).astimezone(tz)
            time_label = f"{start_dt.strftime('%H:%M')} - {end_dt.strftime('%H:%M')}"
            sort_key = (1, start_dt.strftime("%H:%M"), summary)

        event_key = f"{date_prefix}:{ev.get('id', f'{time_label}_{summary}')}"
        parsed.append(
            {
                "key": event_key,
                "time": time_label,
                "summary": summary,
                "sort_key": sort_key,
            }
        )

    parsed.sort(key=lambda x: x["sort_key"])
    return parsed


class StickyCalendarWidget:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.checked_state = load_checked_state()
        self.events: list[dict] = []
        self.always_on_top = bool(cfg.get("always_on_top", False))
        self._drag_x = 0
        self._drag_y = 0

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.geometry(f"{cfg['width']}x{cfg['height']}+{cfg['pos_x']}+{cfg['pos_y']}")
        self.root.configure(bg=cfg["bg_color"])
        self.root.attributes("-topmost", self.always_on_top)

        self._build_ui()
        self._bind_context_menu()
        self._sync_pin_button(update_status=False)
        self.refresh_async()
        self._schedule_refresh()

    def _build_ui(self) -> None:
        bg = self.cfg["bg_color"]
        header_bg = self.cfg["header_color"]
        font_family = self.cfg["font_family"]

        header = tk.Frame(self.root, bg=header_bg, height=34)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        today_str = datetime.datetime.now(ZoneInfo(self.cfg["timezone"])).strftime("%m/%d (%a)")
        title_lbl = tk.Label(
            header,
            text=f"今日代辦 · {today_str}",
            bg=header_bg,
            fg="#212121",
            font=(font_family, 10, "bold"),
            padx=10,
        )
        title_lbl.pack(side="left", fill="y")

        btn_close = tk.Button(
            header,
            text="✕",
            bg=header_bg,
            fg="#212121",
            bd=0,
            activebackground="#F9A825",
            font=(font_family, 10, "bold"),
            cursor="hand2",
            command=self.root.destroy,
        )
        btn_close.pack(side="right", padx=(0, 4))

        btn_refresh = tk.Button(
            header,
            text="↻",
            bg=header_bg,
            fg="#212121",
            bd=0,
            activebackground="#F9A825",
            font=(font_family, 11, "bold"),
            cursor="hand2",
            command=self.refresh_async,
        )
        btn_refresh.pack(side="right", padx=(0, 2))

        self.btn_pin = tk.Button(
            header,
            text="📌",
            bg=header_bg,
            fg="#212121",
            bd=0,
            activebackground="#F57F17",
            font=(font_family, 10, "bold"),
            cursor="hand2",
            command=self.toggle_always_on_top,
        )
        self.btn_pin.pack(side="right", padx=(0, 2))

        for widget in (header, title_lbl):
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)

        container = tk.Frame(self.root, bg=bg)
        container.pack(fill="both", expand=True, padx=8, pady=8)

        self.canvas = tk.Canvas(container, bg=bg, highlightthickness=0, bd=0)
        scrollbar = tk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas, bg=bg)

        self.list_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_window = self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfig(self.canvas_window, width=e.width),
        )
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Button-4>", self._on_mousewheel)
        self.canvas.bind_all("<Button-5>", self._on_mousewheel)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.status_lbl = tk.Label(
            self.root,
            text="同步中...",
            bg=bg,
            fg=self.cfg["done_color"],
            font=(font_family, 8),
            anchor="w",
            padx=10,
            pady=4,
        )
        self.status_lbl.pack(fill="x", side="bottom")

    def _bind_context_menu(self) -> None:
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="切換釘選最上層", command=self.toggle_always_on_top)
        menu.add_command(label="立即同步 Google 日曆", command=self.refresh_async)
        menu.add_command(label="清除今日勾選紀錄", command=self._clear_today_checks)
        menu.add_separator()
        menu.add_command(label="結束小工具", command=self.root.destroy)

        def show_menu(event):
            menu.tk_popup(event.x_root, event.y_root)

        self.root.bind("<Button-3>", show_menu)

    def toggle_always_on_top(self) -> None:
        self.always_on_top = not self.always_on_top
        self.root.attributes("-topmost", self.always_on_top)
        if self.always_on_top:
            self.root.lift()
        self.cfg["always_on_top"] = self.always_on_top
        save_config(self.cfg)
        self._sync_pin_button(update_status=True)

    def _sync_pin_button(self, update_status: bool = True) -> None:
        if self.always_on_top:
            self.btn_pin.config(bg="#F9A825", relief="sunken")
            if update_status:
                self.status_lbl.config(text="已釘選在最上層")
        else:
            self.btn_pin.config(bg=self.cfg["header_color"], relief="flat")
            if update_status:
                self.status_lbl.config(text="已取消最上層釘選")

    def _start_drag(self, event) -> None:
        self._drag_x = event.x
        self._drag_y = event.y

    def _on_drag(self, event) -> None:
        x = self.root.winfo_x() + (event.x - self._drag_x)
        y = self.root.winfo_y() + (event.y - self._drag_y)
        self.root.geometry(f"+{x}+{y}")

    def _on_mousewheel(self, event) -> None:
        if getattr(event, "num", None) == 4:
            self.canvas.yview_scroll(-3, "units")
        elif getattr(event, "num", None) == 5:
            self.canvas.yview_scroll(3, "units")
        elif getattr(event, "delta", 0):
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _clear_today_checks(self) -> None:
        for ev in self.events:
            self.checked_state.pop(ev["key"], None)
        save_checked_state(self.checked_state)
        self._render_events()

    def _toggle_event(self, event_key: str, var: tk.BooleanVar) -> None:
        if var.get():
            self.checked_state[event_key] = True
        else:
            self.checked_state.pop(event_key, None)
        save_checked_state(self.checked_state)
        self._render_events()

    def refresh_async(self) -> None:
        self.status_lbl.config(text="同步中...")
        threading.Thread(target=self._fetch_worker, daemon=True).start()

    def _fetch_worker(self) -> None:
        try:
            events = fetch_today_events(self.cfg["calendar_id"], self.cfg["timezone"])
            self.root.after(0, lambda: self._on_fetch_success(events))
        except Exception as exc:
            self.root.after(0, lambda: self._on_fetch_error(str(exc)))

    def _on_fetch_success(self, events: list[dict]) -> None:
        self.events = events
        self._render_events()
        now_str = datetime.datetime.now(ZoneInfo(self.cfg["timezone"])).strftime("%H:%M")
        self.status_lbl.config(text=f"已同步 · {now_str}（共 {len(events)} 項）")

    def _on_fetch_error(self, err_msg: str) -> None:
        self.status_lbl.config(text=f"同步失敗：{err_msg[:45]}")
        self._render_events(error_msg=err_msg)

    def _render_events(self, error_msg: str | None = None) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()

        bg = self.cfg["bg_color"]
        font_family = self.cfg["font_family"]

        if error_msg and not self.events:
            tk.Label(
                self.list_frame,
                text=f"無法讀取日曆：\n{error_msg}",
                bg=bg,
                fg="#B71C1C",
                font=(font_family, 9),
                justify="left",
                wraplength=self.cfg["width"] - 36,
            ).pack(anchor="w", pady=8)
            return

        if not self.events:
            tk.Label(
                self.list_frame,
                text="今天沒有日曆事件 🎉",
                bg=bg,
                fg=self.cfg["done_color"],
                font=(font_family, 10),
            ).pack(anchor="w", pady=12)
            return

        for ev in self.events:
            row = tk.Frame(self.list_frame, bg=bg)
            row.pack(fill="x", pady=4)

            is_checked = bool(self.checked_state.get(ev["key"], False))
            var = tk.BooleanVar(value=is_checked)

            cb = tk.Checkbutton(
                row,
                variable=var,
                bg=bg,
                activebackground=bg,
                bd=0,
                highlightthickness=0,
                command=lambda k=ev["key"], v=var: self._toggle_event(k, v),
            )
            cb.pack(side="left", anchor="n", padx=(0, 4))

            text_box = tk.Frame(row, bg=bg)
            text_box.pack(side="left", fill="x", expand=True)

            time_font = (font_family, 8, "overstrike" if is_checked else "normal")
            title_font = (font_family, 10, "overstrike" if is_checked else "bold")
            fg_color = self.cfg["done_color"] if is_checked else self.cfg["text_color"]

            tk.Label(
                text_box,
                text=ev["time"],
                bg=bg,
                fg=self.cfg["done_color"],
                font=time_font,
                anchor="w",
            ).pack(fill="x")

            title_lbl = tk.Label(
                text_box,
                text=ev["summary"],
                bg=bg,
                fg=fg_color,
                font=title_font,
                anchor="w",
                justify="left",
                wraplength=self.cfg["width"] - 68,
            )
            title_lbl.pack(fill="x")
            title_lbl.bind("<Button-1>", lambda e, c=cb: c.invoke())

    def _schedule_refresh(self) -> None:
        interval_ms = max(1, int(self.cfg["refresh_minutes"])) * 60 * 1000
        self.root.after(interval_ms, self._periodic_refresh)

    def _periodic_refresh(self) -> None:
        self.refresh_async()
        self._schedule_refresh()

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    cfg = load_config()
    StickyCalendarWidget(cfg).run()
