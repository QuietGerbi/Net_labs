from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from . import theme
from ..node import GameRow, View
from ..proto import snakes_pb2 as pb

COLUMNS = (
    ("name", "Игра", 170), ("host", "MASTER", 150), ("players", "Участники", 80),
    ("field", "Поле", 70), ("food", "Еда", 45), ("delay", "Ход, мс", 65),
    ("join", "Мест", 60), ("src", "Источник", 110),
)


class LobbyFrame(ttk.Frame):
    def __init__(self, master, default_name: str, on_join: Callable, on_create: Callable) -> None:
        super().__init__(master, padding=12)
        self._on_join, self._on_create = on_join, on_create
        self._rows = ()
        self._sort_key = "food"
        self._sort_desc = True

        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="Ваше имя:").pack(side="left")
        self.player = tk.StringVar(value=default_name)
        ttk.Entry(top, textvariable=self.player, width=22).pack(side="left", padx=8)
        self.server_label = tk.Label(top, anchor="e")
        self.server_label.pack(side="right")

        ttk.Label(self, text="Найденные игры (обновляется автоматически)",
                  font=("TkDefaultFont", 11, "bold")).pack(anchor="w", pady=(12, 4))
        self.tree = ttk.Treeview(self, columns=[c[0] for c in COLUMNS], show="headings", height=12)
        for key, title, width in COLUMNS:
            self.tree.heading(key, text=title, command=lambda k=key: self._sort_by(k))
            self.tree.column(key, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self._join(pb.PLAYING))
        self._update_headings()

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(10, 0))
        self.btn_play = ttk.Button(bar, text="Играть", command=lambda: self._join(pb.PLAYING))
        self.btn_watch = ttk.Button(bar, text="Смотреть", command=lambda: self._join(pb.VIEWING))
        self.btn_create = ttk.Button(bar, text="Создать игру…", command=on_create)
        for b in (self.btn_play, self.btn_watch):
            b.pack(side="left", padx=(0, 8))
        self.btn_create.pack(side="right")
        self.status = ttk.Label(self, text="", foreground=theme.HINT)
        self.status.pack(anchor="w", pady=(8, 0))

    def player_name(self) -> str:
        return self.player.get().strip()

    def _selected(self) -> Optional[GameRow]:
        sel = self.tree.selection()
        if not sel:
            return None
        return next((r for r in self._rows if self._iid(r) == sel[0]), None)

    @staticmethod
    def _iid(r: GameRow) -> str:
        return f"{r.name}|{r.endpoint[0]}:{r.endpoint[1]}"

    def _join(self, status: int) -> None:
        row = self._selected()
        if row is not None:
            self._on_join(row, status)

    _TEXT_KEYS = ("name", "host", "src")

    def _sort_value(self, r: GameRow, key: str):
        if key == "name":
            return r.name
        if key == "host":
            return f"{r.endpoint[0]}:{r.endpoint[1]}"
        if key == "players":
            return r.players
        if key == "field":
            return r.width * r.height
        if key == "food":
            return r.food_static
        if key == "delay":
            return r.state_delay_ms
        if key == "join":
            return 1 if r.can_join else 0
        return ", ".join(r.sources)

    def _ordered_rows(self):
        rows = sorted(self._rows, key=lambda r: (r.name, r.endpoint))
        rows.sort(key=lambda r: self._sort_value(r, self._sort_key), reverse=self._sort_desc)
        return rows

    def _update_headings(self) -> None:
        arrow = " ▼" if self._sort_desc else " ▲"
        for key, title, _ in COLUMNS:
            self.tree.heading(key, text=title + (arrow if key == self._sort_key else ""))

    def _sort_by(self, key: str) -> None:
        if key == self._sort_key:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_key = key
            self._sort_desc = key not in self._TEXT_KEYS
        self._update_headings()
        self._render()

    def _render(self) -> None:
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for r in self._ordered_rows():
            self.tree.insert("", "end", iid=self._iid(r), values=(
                r.name, f"{r.endpoint[0]}:{r.endpoint[1]}", f"{r.players}/6", f"{r.width}×{r.height}",
                r.food_static, r.state_delay_ms, "есть" if r.can_join else "нет", ", ".join(r.sources)))
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])

    def update_view(self, view: View) -> None:
        text, color = theme.SERVER_TEXT[view.server_state]
        self.server_label.config(text=text, fg=color, bg=self.winfo_toplevel().cget("bg"))
        connecting = view.phase == "connecting"
        for b in (self.btn_play, self.btn_watch, self.btn_create):
            b.state(["disabled"] if connecting else ["!disabled"])
        self.status.config(text="Подключение к игре…" if connecting else "")
        if view.games == self._rows:
            return
        self._rows = view.games
        self._render()
