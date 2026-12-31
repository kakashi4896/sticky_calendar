from __future__ import annotations

import datetime
import json
import os
import re
import tkinter as tk
from tkinter import messagebox
import uuid
from zoneinfo import ZoneInfo

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "offline_config.json")
DATA_PATH = os.path.join(BASE_DIR, "todos.json")

DUE_PATTERN = re.compile(
    r"^(?:(?P<date>\d{4}[-/]\d{1,2}[-/]\d{1,2}))?"
    r"(?:\s+)?"
    r"(?:(?P<start>\d{1,2}:\d{2})(?:\s*-\s*(?P<end>\d{1,2}:\d{2}))?)?$"
)


def load_config() -> dict:
    defaults = {
        "timezone": "Asia/Taipei",
        "always_on_top": False,
        "width": 320,
        "height": 420,
        "pos_x": 1150,
        "pos_y": 120,
        "bg_color": "#FFF59D",
        "header_color": "#FBC02D",
        "history_bg_color": "#FFFDE7",
        "history_header_color": "#F9A825",
        "text_color": "#212121",
        "done_color": "#757575",
        "overdue_color": "#C62828",
        "overdue_bg_color": "#FFEBEE",
        "font_family": "Microsoft JhengHei UI",
    }
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                defaults.update(json.load(f))
        except (json.JSONDecodeError, OSError):
            pass
    return defaults


def save_config(cfg: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def load_todos() -> list[dict]:
    if os.path.exists(DATA_PATH):
        try:
            with open(DATA_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []
    return []


def save_todos(todos: list[dict]) -> None:
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(todos, f, ensure_ascii=False, indent=2)


def now_local(tz_name: str) -> datetime.datetime:
    return datetime.datetime.now(ZoneInfo(tz_name))


def _parse_hm(hm: str) -> datetime.time | None:
    parts = hm.split(":")
    if len(parts) != 2:
        return None
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return datetime.time(hour, minute)


def parse_and_validate_due_date(
    raw: str, tz_name: str
) -> tuple[bool, str, str, bool]:
    today = now_local(tz_name).date()
    text = raw.strip()
    if not text:
        return True, "", "", False

    m = DUE_PATTERN.fullmatch(text)
    if not m:
        return (
            False,
            "",
            "格式錯誤。請用 YYYY-MM-DD、HH:MM 或 YYYY-MM-DD 14:00-15:30",
            False,
        )

    date_str = m.group("date")
    start_str = m.group("start")
    end_str = m.group("end")

    if not date_str and not start_str:
        return False, "", "請輸入有效的日期或時段，或留空", False

    parsed_date: datetime.date = today
    has_explicit_date = False
    if date_str:
        has_explicit_date = True
        normalized_date_raw = date_str.replace("/", "-")
        parts = normalized_date_raw.split("-")
        if len(parts) != 3:
            return False, "", f"無效的日期：{date_str}", False
        iso_date = f"{parts[0]}-{parts[1].zfill(2)}-{parts[2].zfill(2)}"
        try:
            parsed_date = datetime.date.fromisoformat(iso_date)
        except ValueError:
            return False, "", f"無效的日期：{date_str}（請檢查月日與閏年）", False

    start_time: datetime.time | None = None
    end_time: datetime.time | None = None

    if start_str:
        start_time = _parse_hm(start_str)
        if not start_time:
            return False, "", f"無效的時間：{start_str}", False

    if end_str:
        if not start_time:
            return False, "", "缺少開始時間", False
        end_time = _parse_hm(end_str)
        if not end_time:
            return False, "", f"無效的結束時間：{end_str}", False
        if end_time <= start_time:
            return False, "", "結束時間必須晚於開始時間", False

    if start_time and end_time:
        normalized = (
            f"{parsed_date.isoformat()} "
            f"{start_time.strftime('%H:%M')}-{end_time.strftime('%H:%M')}"
        )
    elif start_time:
        normalized = f"{parsed_date.isoformat()} {start_time.strftime('%H:%M')}"
    else:
        normalized = parsed_date.isoformat()

    if has_explicit_date and parsed_date < today:
        return (
            True,
            normalized,
            f"輸入的日期（{parsed_date.isoformat()}）早於今天，仍會儲存並標示為已逾期，確定嗎？",
            True,
        )

    return True, normalized, "", False


def is_todo_overdue(item: dict, tz_name: str) -> bool:
    if item.get("completed_at"):
        return False

    due_text = (item.get("due_date") or "").strip()
    if not due_text:
        return False

    now = now_local(tz_name)
    today = now.date()

    parts = due_text.split()
    try:
        due_date = datetime.date.fromisoformat(parts[0])
    except ValueError:
        return False

    if due_date < today:
        return True
    if due_date > today:
        return False

    if len(parts) >= 2:
        time_part = parts[1]
        target_hm = time_part.split("-")[-1] if "-" in time_part else time_part
        target_time = _parse_hm(target_hm)
        if target_time:
            deadline = datetime.datetime.combine(due_date, target_time, tzinfo=now.tzinfo)
            return now > deadline

    return False


def make_draggable(window: tk.Tk | tk.Toplevel, widgets: tuple[tk.Widget, ...]) -> None:
    state = {"x": 0, "y": 0}

    def start_drag(event):
        state["x"] = event.x
        state["y"] = event.y

    def on_drag(event):
        x = window.winfo_x() + (event.x - state["x"])
        y = window.winfo_y() + (event.y - state["y"])
        window.geometry(f"+{x}+{y}")

    for w in widgets:
        w.bind("<ButtonPress-1>", start_drag)
        w.bind("<B1-Motion>", on_drag)


class ScrollableStickyList:
    """封裝 Canvas 捲動與邊界保護，避免項目少時位移或卡死"""

    def __init__(self, parent: tk.Misc, bg: str):
        self.container = tk.Frame(parent, bg=bg)
        self.container.pack(fill="both", expand=True, padx=8, pady=8)

        self.canvas = tk.Canvas(self.container, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = tk.Scrollbar(self.container, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas, bg=bg)

        self.canvas_window = self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self._can_scroll = False

        self.list_frame.bind("<Configure>", self._sync_scroll_region)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.list_frame.bind("<MouseWheel>", self._on_mousewheel)

        self.canvas.pack(side="left", fill="both", expand=True)

    def bind_subtree_wheel(self, widget: tk.Misc) -> None:
        widget.bind("<MouseWheel>", self._on_mousewheel)
        for child in widget.winfo_children():
            self.bind_subtree_wheel(child)

    def _on_canvas_configure(self, event) -> None:
        self.canvas.itemconfig(self.canvas_window, width=event.width)
        self._sync_scroll_region()

    def _sync_scroll_region(self, event=None) -> None:
        self.canvas.update_idletasks()
        bbox = self.canvas.bbox("all")
        if not bbox:
            self._can_scroll = False
            self.scrollbar.pack_forget()
            self.canvas.yview_moveto(0.0)
            return

        content_h = bbox[3] - bbox[1]
        view_h = max(1, self.canvas.winfo_height())

        if content_h <= view_h + 2:
            self._can_scroll = False
            self.scrollbar.pack_forget()
            self.canvas.configure(scrollregion=(0, 0, bbox[2], view_h))
            self.canvas.yview_moveto(0.0)
        else:
            self._can_scroll = True
            self.canvas.configure(scrollregion=bbox)
            if not self.scrollbar.winfo_manager():
                self.scrollbar.pack(side="right", fill="y")

    def _on_mousewheel(self, event) -> str:
        if not self._can_scroll:
            self.canvas.yview_moveto(0.0)
            return "break"

        delta = getattr(event, "delta", 0)
        if not delta:
            return "break"

        steps = -2 if delta > 0 else 2
        top, bottom = self.canvas.yview()
        if steps < 0 and top <= 0.0:
            self.canvas.yview_moveto(0.0)
            return "break"
        if steps > 0 and bottom >= 1.0:
            self.canvas.yview_moveto(1.0)
            return "break"

        self.canvas.yview_scroll(steps, "units")
        return "break"

    def reset_view(self) -> None:
        self.canvas.yview_moveto(0.0)
        self._sync_scroll_region()


class AddTodoDialog(tk.Toplevel):
    def __init__(self, parent: tk.Tk, cfg: dict, on_submit):
        super().__init__(parent)
        self.cfg = cfg
        self.on_submit = on_submit

        bg = cfg["bg_color"]
        header_bg = cfg["header_color"]
        font_family = cfg["font_family"]

        self.overrideredirect(True)
        self.configure(bg=bg, highlightthickness=1, highlightbackground="#E0C946")
        self.attributes("-topmost", True)

        px = parent.winfo_x() + 20
        py = parent.winfo_y() + 60
        self.geometry(f"310x245+{px}+{py}")

        header = tk.Frame(self, bg=header_bg, height=30)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        title_lbl = tk.Label(
            header,
            text="➕ 新增待辦事項",
            bg=header_bg,
            fg="#212121",
            font=(font_family, 9, "bold"),
            padx=8,
        )
        title_lbl.pack(side="left", fill="y")

        tk.Button(
            header,
            text="✕",
            bg=header_bg,
            fg="#212121",
            bd=0,
            activebackground="#F9A825",
            font=(font_family, 9, "bold"),
            cursor="hand2",
            command=self.destroy,
        ).pack(side="right", padx=4)

        make_draggable(self, (header, title_lbl))

        body = tk.Frame(self, bg=bg, padx=12, pady=10)
        body.pack(fill="both", expand=True)

        tk.Label(
            body,
            text="事項名稱（必填）",
            bg=bg,
            fg="#212121",
            font=(font_family, 9, "bold"),
            anchor="w",
        ).pack(fill="x")

        self.title_entry = tk.Entry(body, font=(font_family, 10), relief="solid", bd=1)
        self.title_entry.pack(fill="x", pady=(2, 8))
        self.title_entry.focus_set()

        tk.Label(
            body,
            text="日期／時段（選填，留空為無期限）",
            bg=bg,
            fg="#555555",
            font=(font_family, 8),
            anchor="w",
        ).pack(fill="x")

        self.date_entry = tk.Entry(body, font=(font_family, 9), relief="solid", bd=1)
        self.date_entry.pack(fill="x", pady=(2, 6))

        self.err_lbl = tk.Label(
            body,
            text="",
            bg=bg,
            fg="#B71C1C",
            font=(font_family, 8),
            anchor="w",
            justify="left",
            wraplength=280,
        )
        self.err_lbl.pack(fill="x")

        btn_row = tk.Frame(body, bg=bg)
        btn_row.pack(fill="x", side="bottom", pady=(4, 0))

        tk.Button(
            btn_row,
            text="取消",
            bg="#FFE082",
            fg="#212121",
            bd=0,
            padx=10,
            pady=4,
            font=(font_family, 9),
            cursor="hand2",
            command=self.destroy,
        ).pack(side="right", padx=(6, 0))

        tk.Button(
            btn_row,
            text="儲存",
            bg="#FBC02D",
            fg="#212121",
            bd=0,
            padx=12,
            pady=4,
            font=(font_family, 9, "bold"),
            cursor="hand2",
            command=self._submit,
        ).pack(side="right")

        self.title_entry.bind("<Return>", lambda e: self._submit())
        self.date_entry.bind("<Return>", lambda e: self._submit())
        self.bind("<Escape>", lambda e: self.destroy())

    def _submit(self) -> None:
        self.err_lbl.config(text="")
        title = self.title_entry.get().strip()
        raw_due = self.date_entry.get().strip()
        if not title:
            self.err_lbl.config(text="請輸入事項名稱")
            self.title_entry.focus_set()
            return

        ok, normalized_due, msg, is_warning = parse_and_validate_due_date(
            raw_due, self.cfg["timezone"]
        )
        if not ok:
            self.err_lbl.config(text=msg)
            self.date_entry.focus_set()
            return

        if is_warning:
            was_topmost = self.attributes("-topmost")
            self.attributes("-topmost", False)
            confirmed = messagebox.askyesno("日期提醒", msg, parent=self)
            self.attributes("-topmost", was_topmost)
            if not confirmed:
                self.date_entry.focus_set()
                return

        self.on_submit(title, normalized_due)
        self.destroy()


class AllTodosWindow(tk.Toplevel):
    def __init__(self, app: OfflineStickyTodoApp):
        super().__init__(app.root)
        self.app = app
        cfg = app.cfg

        bg = cfg.get("history_bg_color", "#FFFDE7")
        header_bg = cfg.get("history_header_color", "#F9A825")
        font_family = cfg["font_family"]

        self.overrideredirect(True)
        self.configure(bg=bg, highlightthickness=1, highlightbackground="#E0C946")
        self.attributes("-topmost", app.always_on_top)

        px = max(20, app.root.winfo_x() - cfg["width"] - 16)
        py = app.root.winfo_y()
        self.geometry(f"{cfg['width'] + 20}x{cfg['height'] + 40}+{px}+{py}")

        header = tk.Frame(self, bg=header_bg, height=34)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        title_lbl = tk.Label(
            header,
            text="📋 所有待辦（新 → 舊）",
            bg=header_bg,
            fg="#212121",
            font=(font_family, 10, "bold"),
            padx=10,
        )
        title_lbl.pack(side="left", fill="y")

        tk.Button(
            header,
            text="✕",
            bg=header_bg,
            fg="#212121",
            bd=0,
            activebackground="#F57F17",
            font=(font_family, 10, "bold"),
            cursor="hand2",
            command=self._on_close,
        ).pack(side="right", padx=4)

        make_draggable(self, (header, title_lbl))

        self.scroll_list = ScrollableStickyList(self, bg=bg)

        self.footer_lbl = tk.Label(
            self,
            text="",
            bg=bg,
            fg=cfg["done_color"],
            font=(font_family, 8),
            anchor="w",
            padx=10,
            pady=4,
        )
        self.footer_lbl.pack(fill="x", side="bottom")

        self.render()

    def _on_close(self) -> None:
        self.app.history_window = None
        self.destroy()

    def render(self) -> None:
        list_frame = self.scroll_list.list_frame
        for child in list_frame.winfo_children():
            child.destroy()

        cfg = self.app.cfg
        bg = cfg.get("history_bg_color", "#FFFDE7")
        font_family = cfg["font_family"]
        overdue_fg = cfg.get("overdue_color", "#C62828")
        overdue_bg = cfg.get("overdue_bg_color", "#FFEBEE")

        sorted_todos = sorted(
            self.app.todos,
            key=lambda x: x.get("created_at", ""),
            reverse=True,
        )

        overdue_cnt = sum(1 for x in sorted_todos if is_todo_overdue(x, cfg["timezone"]))
        self.footer_lbl.config(
            text=f"共 {len(sorted_todos)} 筆 · 已逾期 {overdue_cnt} 筆（todos.json）"
        )

        if not sorted_todos:
            tk.Label(
                list_frame,
                text="目前尚無任何待辦紀錄",
                bg=bg,
                fg=cfg["done_color"],
                font=(font_family, 10),
            ).pack(anchor="w", pady=12)
            self.scroll_list.reset_view()
            return

        for item in sorted_todos:
            is_done = bool(item.get("completed_at"))
            is_overdue = is_todo_overdue(item, cfg["timezone"])
            row_bg = overdue_bg if is_overdue else bg

            row = tk.Frame(
                list_frame,
                bg=row_bg,
                highlightthickness=1 if is_overdue else 0,
                highlightbackground=overdue_fg if is_overdue else row_bg,
                padx=4,
                pady=3,
            )
            row.pack(fill="x", pady=4)

            var = tk.BooleanVar(value=is_done)
            cb = tk.Checkbutton(
                row,
                variable=var,
                bg=row_bg,
                activebackground=row_bg,
                bd=0,
                highlightthickness=0,
                command=lambda tid=item["id"], v=var: self.app.toggle_todo(tid, v.get()),
            )
            cb.pack(side="left", anchor="n", padx=(0, 4))

            tk.Button(
                row,
                text="🗑",
                bg=row_bg,
                fg=cfg["done_color"],
                bd=0,
                activebackground="#FFE082",
                font=(font_family, 8),
                cursor="hand2",
                command=lambda tid=item["id"], title=item["title"]: self.app.delete_todo(
                    tid, title, parent=self
                ),
            ).pack(side="right", anchor="n", padx=(4, 0))

            text_box = tk.Frame(row, bg=row_bg)
            text_box.pack(side="left", fill="x", expand=True)

            title_font = (font_family, 10, "overstrike" if is_done else "bold")
            fg_color = (
                cfg["done_color"]
                if is_done
                else (overdue_fg if is_overdue else cfg["text_color"])
            )

            title_lbl = tk.Label(
                text_box,
                text=item["title"],
                bg=row_bg,
                fg=fg_color,
                font=title_font,
                anchor="w",
                justify="left",
                wraplength=cfg["width"] - 86,
            )
            title_lbl.pack(fill="x")
            title_lbl.bind("<Button-1>", lambda e, c=cb: c.invoke())

            meta_parts = []
            if is_overdue:
                meta_parts.append("⚠️ 已逾期")
            if item.get("due_date"):
                meta_parts.append(f"📅 {item['due_date']}")
            created_short = item.get("created_at", "")[:16].replace("T", " ")
            if created_short:
                meta_parts.append(f"建立 {created_short}")
            if is_done:
                done_short = item["completed_at"][11:16]
                meta_parts.append(f"✅ 完成 {done_short}")

            tk.Label(
                text_box,
                text=" · ".join(meta_parts),
                bg=row_bg,
                fg=overdue_fg if is_overdue else cfg["done_color"],
                font=(font_family, 7, "bold" if is_overdue else "normal"),
                anchor="w",
                justify="left",
                wraplength=cfg["width"] - 86,
            ).pack(fill="x")

        self.scroll_list.bind_subtree_wheel(list_frame)
        self.scroll_list.reset_view()


class OfflineStickyTodoApp:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.todos: list[dict] = load_todos()
        self.always_on_top = bool(cfg.get("always_on_top", False))
        self.history_window: AllTodosWindow | None = None
        self._last_date_str = now_local(cfg["timezone"]).strftime("%Y-%m-%d")

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.geometry(f"{cfg['width']}x{cfg['height']}+{cfg['pos_x']}+{cfg['pos_y']}")
        self.root.configure(bg=cfg["bg_color"])
        self.root.attributes("-topmost", self.always_on_top)

        self._build_ui()
        self._bind_context_menu()
        self._sync_pin_button()
        self.render_today()
        self._schedule_day_check()

    def _build_ui(self) -> None:
        bg = self.cfg["bg_color"]
        header_bg = self.cfg["header_color"]
        font_family = self.cfg["font_family"]

        header = tk.Frame(self.root, bg=header_bg, height=34)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        self.title_lbl = tk.Label(
            header,
            text=self._format_header_title(),
            bg=header_bg,
            fg="#212121",
            font=(font_family, 10, "bold"),
            padx=8,
        )
        self.title_lbl.pack(side="left", fill="y")

        tk.Button(
            header,
            text="✕",
            bg=header_bg,
            fg="#212121",
            bd=0,
            activebackground="#F9A825",
            font=(font_family, 10, "bold"),
            cursor="hand2",
            command=self.root.destroy,
        ).pack(side="right", padx=(0, 4))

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

        tk.Button(
            header,
            text="📋",
            bg=header_bg,
            fg="#212121",
            bd=0,
            activebackground="#F9A825",
            font=(font_family, 10),
            cursor="hand2",
            command=self.open_all_todos_window,
        ).pack(side="right", padx=(0, 2))

        tk.Button(
            header,
            text="➕",
            bg=header_bg,
            fg="#212121",
            bd=0,
            activebackground="#F9A825",
            font=(font_family, 10, "bold"),
            cursor="hand2",
            command=self.open_add_dialog,
        ).pack(side="right", padx=(0, 2))

        make_draggable(self.root, (header, self.title_lbl))

        self.scroll_list = ScrollableStickyList(self.root, bg=bg)

        self.status_lbl = tk.Label(
            self.root,
            text="",
            bg=bg,
            fg=self.cfg["done_color"],
            font=(font_family, 8),
            anchor="w",
            padx=10,
            pady=4,
        )
        self.status_lbl.pack(fill="x", side="bottom")

    def _format_header_title(self) -> str:
        d = now_local(self.cfg["timezone"]).strftime("%m/%d (%a)")
        return f"📝 今日待辦 · {d}"

    def _bind_context_menu(self) -> None:
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="➕ 新增待辦事項", command=self.open_add_dialog)
        menu.add_command(label="📋 檢視所有事項（新 → 舊）", command=self.open_all_todos_window)
        menu.add_command(label="📌 切換釘選最上層", command=self.toggle_always_on_top)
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
        if self.history_window and self.history_window.winfo_exists():
            self.history_window.attributes("-topmost", self.always_on_top)
        self.cfg["always_on_top"] = self.always_on_top
        save_config(self.cfg)
        self._sync_pin_button()

    def _sync_pin_button(self) -> None:
        if self.always_on_top:
            self.btn_pin.config(bg="#F9A825", relief="sunken")
        else:
            self.btn_pin.config(bg=self.cfg["header_color"], relief="flat")

    def open_add_dialog(self) -> None:
        AddTodoDialog(self.root, self.cfg, self.add_todo)

    def open_all_todos_window(self) -> None:
        if self.history_window and self.history_window.winfo_exists():
            self.history_window.lift()
            self.history_window.render()
            return
        self.history_window = AllTodosWindow(self)

    def add_todo(self, title: str, due_date: str) -> None:
        new_item = {
            "id": str(uuid.uuid4()),
            "title": title,
            "due_date": due_date,
            "created_at": now_local(self.cfg["timezone"]).isoformat(timespec="seconds"),
            "completed_at": None,
        }
        self.todos.append(new_item)
        save_todos(self.todos)
        self.render_today()
        if self.history_window and self.history_window.winfo_exists():
            self.history_window.render()

    def toggle_todo(self, todo_id: str, checked: bool) -> None:
        for item in self.todos:
            if item["id"] == todo_id:
                item["completed_at"] = (
                    now_local(self.cfg["timezone"]).isoformat(timespec="seconds")
                    if checked
                    else None
                )
                break
        save_todos(self.todos)
        self.render_today()
        if self.history_window and self.history_window.winfo_exists():
            self.history_window.render()

    def delete_todo(self, todo_id: str, title: str, parent: tk.Misc | None = None) -> None:
        target = parent or self.root
        was_topmost = self.always_on_top
        if was_topmost:
            self.root.attributes("-topmost", False)
            if self.history_window and self.history_window.winfo_exists():
                self.history_window.attributes("-topmost", False)

        confirmed = messagebox.askyesno(
            "刪除待辦事項",
            f"確定要永久刪除這筆紀錄嗎？\n\n{title}",
            parent=target,
        )

        if was_topmost:
            self.root.attributes("-topmost", True)
            if self.history_window and self.history_window.winfo_exists():
                self.history_window.attributes("-topmost", True)

        if not confirmed:
            return

        self.todos = [item for item in self.todos if item["id"] != todo_id]
        save_todos(self.todos)
        self.render_today()
        if self.history_window and self.history_window.winfo_exists():
            self.history_window.render()

    def _get_today_visible_todos(self) -> list[dict]:
        today_str = now_local(self.cfg["timezone"]).strftime("%Y-%m-%d")
        visible = []
        for item in self.todos:
            completed_at = item.get("completed_at")
            if not completed_at:
                visible.append(item)
            elif completed_at.startswith(today_str):
                visible.append(item)

        def sort_key(x: dict):
            is_done = 1 if x.get("completed_at") else 0
            is_overdue = 0 if is_todo_overdue(x, self.cfg["timezone"]) else 1
            return (is_done, is_overdue, x.get("created_at", ""))

        visible.sort(key=sort_key)
        return visible

    def render_today(self) -> None:
        list_frame = self.scroll_list.list_frame
        for child in list_frame.winfo_children():
            child.destroy()

        bg = self.cfg["bg_color"]
        font_family = self.cfg["font_family"]
        overdue_fg = self.cfg.get("overdue_color", "#C62828")
        overdue_bg = self.cfg.get("overdue_bg_color", "#FFEBEE")
        visible = self._get_today_visible_todos()

        undone_cnt = sum(1 for x in visible if not x.get("completed_at"))
        overdue_cnt = sum(1 for x in visible if is_todo_overdue(x, self.cfg["timezone"]))
        done_today_cnt = len(visible) - undone_cnt
        status_text = f"待辦 {undone_cnt} · 今日完成 {done_today_cnt}"
        if overdue_cnt:
            status_text += f" · ⚠️ 逾期 {overdue_cnt}"
        self.status_lbl.config(
            text=status_text,
            fg=overdue_fg if overdue_cnt else self.cfg["done_color"],
        )

        if not visible:
            tk.Label(
                list_frame,
                text="目前沒有待辦事項 🎉\n點右上角 ➕ 新增一筆吧！",
                bg=bg,
                fg=self.cfg["done_color"],
                font=(font_family, 10),
                justify="left",
            ).pack(anchor="w", pady=16, padx=4)
            self.scroll_list.reset_view()
            return

        for item in visible:
            is_done = bool(item.get("completed_at"))
            is_overdue = is_todo_overdue(item, self.cfg["timezone"])
            row_bg = overdue_bg if is_overdue else bg

            row = tk.Frame(
                list_frame,
                bg=row_bg,
                highlightthickness=1 if is_overdue else 0,
                highlightbackground=overdue_fg if is_overdue else row_bg,
                padx=4,
                pady=3,
            )
            row.pack(fill="x", pady=4)

            var = tk.BooleanVar(value=is_done)
            cb = tk.Checkbutton(
                row,
                variable=var,
                bg=row_bg,
                activebackground=row_bg,
                bd=0,
                highlightthickness=0,
                command=lambda tid=item["id"], v=var: self.toggle_todo(tid, v.get()),
            )
            cb.pack(side="left", anchor="n", padx=(0, 4))

            tk.Button(
                row,
                text="🗑",
                bg=row_bg,
                fg=self.cfg["done_color"],
                bd=0,
                activebackground="#FFE082",
                font=(font_family, 8),
                cursor="hand2",
                command=lambda tid=item["id"], title=item["title"]: self.delete_todo(tid, title),
            ).pack(side="right", anchor="n", padx=(4, 0))

            text_box = tk.Frame(row, bg=row_bg)
            text_box.pack(side="left", fill="x", expand=True)

            title_font = (font_family, 10, "overstrike" if is_done else "bold")
            fg_color = (
                self.cfg["done_color"]
                if is_done
                else (overdue_fg if is_overdue else self.cfg["text_color"])
            )

            title_lbl = tk.Label(
                text_box,
                text=item["title"],
                bg=row_bg,
                fg=fg_color,
                font=title_font,
                anchor="w",
                justify="left",
                wraplength=self.cfg["width"] - 94,
            )
            title_lbl.pack(fill="x")
            title_lbl.bind("<Button-1>", lambda e, c=cb: c.invoke())

            sub_parts = []
            if is_overdue:
                sub_parts.append("⚠️ 已逾期")
            if item.get("due_date"):
                sub_parts.append(f"📅 {item['due_date']}")
            if is_done:
                done_time = item["completed_at"][11:16]
                sub_parts.append(f"✅ 完成於 {done_time}")

            if sub_parts:
                tk.Label(
                    text_box,
                    text=" · ".join(sub_parts),
                    bg=row_bg,
                    fg=overdue_fg if is_overdue else self.cfg["done_color"],
                    font=(font_family, 8, "bold" if is_overdue else "normal"),
                    anchor="w",
                ).pack(fill="x")

        self.scroll_list.bind_subtree_wheel(list_frame)
        self.scroll_list.reset_view()

    def _schedule_day_check(self) -> None:
        current_date = now_local(self.cfg["timezone"]).strftime("%Y-%m-%d")
        if current_date != self._last_date_str:
            self._last_date_str = current_date
            self.title_lbl.config(text=self._format_header_title())
        self.render_today()
        if self.history_window and self.history_window.winfo_exists():
            self.history_window.render()
        self.root.after(60 * 1000, self._schedule_day_check)

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    cfg = load_config()
    OfflineStickyTodoApp(cfg).run()