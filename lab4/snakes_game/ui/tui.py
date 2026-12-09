from __future__ import annotations

import curses
import locale
import time
from typing import Optional

from .. import constants as C
from ..model import Config
from ..node import GameRow, Node, View
from ..proto import snakes_pb2 as pb
from ..runner import NetworkRunner

ROLE = {pb.MASTER: "MASTER", pb.DEPUTY: "DEPUTY", pb.NORMAL: "NORMAL"}
STATUS = {pb.PLAYING: "играет", pb.VIEWING: "смотрит"}
SERVER = {
    "off": "сервер курса отключён",
    "resolving": "сервер курса: определяем адрес…",
    "silent": "сервер курса: нет ответа (только LAN)",
    "ok": "сервер курса: на связи",
}
KEYS = {
    "w": pb.UP, "a": pb.LEFT, "s": pb.DOWN, "d": pb.RIGHT,
    "ц": pb.UP, "ф": pb.LEFT, "ы": pb.DOWN, "в": pb.RIGHT,
    curses.KEY_UP: pb.UP, curses.KEY_LEFT: pb.LEFT, curses.KEY_DOWN: pb.DOWN, curses.KEY_RIGHT: pb.RIGHT,
}
MESSAGE_TTL = 8.0
FOOD_PAIR = 7


class Tui:
    def __init__(self, scr, node: Node, default_name: str) -> None:
        self.scr, self.node, self.player = scr, node, default_name
        self.runner = NetworkRunner(node)
        self.sel = 0
        self.msg = ("", 0, 0.0)
        self.seen_error = self.seen_notice = None
        self.closing = False
        curses.curs_set(0)
        curses.use_default_colors()
        for i, col in enumerate([curses.COLOR_CYAN, curses.COLOR_GREEN, curses.COLOR_YELLOW,
                                 curses.COLOR_MAGENTA, curses.COLOR_BLUE, curses.COLOR_WHITE,
                                 curses.COLOR_RED], start=1):
            curses.init_pair(i, col, -1)
        scr.timeout(40)
        scr.keypad(True)


    def run(self) -> None:
        self.runner.start()
        while True:
            if self.closing and not self.runner.alive:
                return
            view = self.runner.view
            self._update_messages(view)
            if view.phase in ("game", "leaving") and view.world is not None:
                self._draw_game(view)
            else:
                self._draw_lobby(view)
            try:
                key = self.scr.get_wch()
            except curses.error:
                continue
            if self.closing:
                continue
            if view.phase in ("game", "leaving") and view.world is not None:
                self._key_game(key, view)
            else:
                self._key_lobby(key, view)


    def _update_messages(self, view: View) -> None:
        if view.error and view.error != self.seen_error:
            self.seen_error = view.error
            self.msg = (view.error[1], curses.color_pair(FOOD_PAIR) | curses.A_BOLD, time.monotonic())
        elif view.notice and view.notice != self.seen_notice:
            self.seen_notice = view.notice
            self.msg = (view.notice[1], curses.color_pair(3) | curses.A_BOLD, time.monotonic())
        if self.msg[0] and time.monotonic() - self.msg[2] > MESSAGE_TTL:
            self.msg = ("", 0, 0.0)

    def _put(self, y: int, x: int, text: str, attr: int = 0) -> None:
        h, w = self.scr.getmaxyx()
        if 0 <= y < h and 0 <= x < w - 1:
            try:
                self.scr.addstr(y, x, text[: w - 1 - x], attr)
            except curses.error:
                pass

    def _footer(self, help_text: str) -> None:
        h, _ = self.scr.getmaxyx()
        self._put(h - 2, 0, self.msg[0], self.msg[1])
        self._put(h - 1, 0, help_text, curses.A_DIM)


    def _draw_lobby(self, view: View) -> None:
        s = self.scr
        s.erase()
        self._put(0, 0, f"ЗМЕЙКА ПО СЕТИ · вы: {self.player} · {SERVER[view.server_state]}", curses.A_BOLD)
        self._put(2, 0, f"{'Игра':<20}{'MASTER':<22}{'Уч.':<5}{'Поле':<9}{'Еда':<5}{'Ход':<7}{'Мест':<6}Источник",
                  curses.A_UNDERLINE)
        games = view.games
        self.sel = max(0, min(self.sel, len(games) - 1))
        for i, g in enumerate(games):
            line = (f"{g.name[:19]:<20}{g.endpoint[0] + ':' + str(g.endpoint[1]):<22}{str(g.players) + '/6':<5}"
                    f"{str(g.width) + 'x' + str(g.height):<9}{g.food_static:<5}{g.state_delay_ms:<7}"
                    f"{'есть' if g.can_join else 'нет':<6}{', '.join(g.sources)}")
            self._put(3 + i, 0, line, curses.A_REVERSE if i == self.sel else 0)
        if not games:
            self._put(3, 0, "Игр пока нет — ищем в LAN и на сервере курса…", curses.A_DIM)
        if view.phase == "connecting":
            self._put(1, 0, "Подключение к игре…", curses.color_pair(3) | curses.A_BOLD)
        self._footer("↑/↓ выбор · Enter/p играть · v смотреть · c создать игру · n сменить имя · q выход")
        s.refresh()

    def _selected(self, view: View) -> Optional[GameRow]:
        return view.games[self.sel] if view.games and 0 <= self.sel < len(view.games) else None

    def _key_lobby(self, key, view: View) -> None:
        busy = view.phase == "connecting"
        if key in (curses.KEY_UP, "k"):
            self.sel -= 1
        elif key in (curses.KEY_DOWN, "j"):
            self.sel += 1
        elif key in ("q", "й", "\x1b"):
            self._quit()
        elif busy:
            return
        elif key == "n":
            self.player = self._prompt("Ваше имя", self.player)
        elif key in ("\n", "p", "g"):
            self._join(view, pb.PLAYING)
        elif key == "v":
            self._join(view, pb.VIEWING)
        elif key == "c":
            self._create()

    def _join(self, view: View, status: int) -> None:
        g = self._selected(view)
        if g is not None:
            self.runner.send("join", g.name, g.endpoint, status, self.player)

    def _create(self) -> None:
        name = self._prompt("Имя игры", "my game")
        player = self._prompt("Ваше имя", self.player)
        where = self._prompt("Где вести игру: l — у себя (я MASTER), s — на сервере курса", "l").lower()
        if where.startswith("s"):
            self.runner.send("create_server", name, player)
            return
        try:
            cfg = Config(int(self._prompt(f"Ширина ({C.FIELD_MIN}-{C.FIELD_MAX})", "40")),
                         int(self._prompt(f"Высота ({C.FIELD_MIN}-{C.FIELD_MAX})", "30")),
                         int(self._prompt(f"Запас еды ({C.FOOD_STATIC_MIN}-{C.FOOD_STATIC_MAX})", "1")),
                         int(self._prompt(f"Интервал хода, мс ({C.STATE_DELAY_MIN}-{C.STATE_DELAY_MAX})", "1000")))
        except ValueError:
            self.msg = ("Введите числа в числовые поля", curses.color_pair(FOOD_PAIR), time.monotonic())
            return
        invite = self._prompt("Пригласить робота с сервера курса? (y/n)", "n").lower().startswith("y")
        self.player = player
        self.runner.send("create_local", name, player, cfg, invite)

    def _prompt(self, label: str, default: str) -> str:
        s = self.scr
        h, w = s.getmaxyx()
        s.timeout(-1)
        curses.echo()
        curses.curs_set(1)
        try:
            self._put(h - 2, 0, " " * (w - 2))
            text = f"{label} [{default}]: "
            self._put(h - 2, 0, text, curses.A_BOLD)
            s.move(h - 2, min(len(text), w - 2))
            raw = s.getstr(h - 2, min(len(text), w - 2), 40)
            value = raw.decode("utf-8", errors="ignore").strip()
        finally:
            curses.noecho()
            curses.curs_set(0)
            s.timeout(40)
        return value or default

    def _quit(self) -> None:
        self.closing = True
        self.runner.send("quit")


    def _key_game(self, key, view: View) -> None:
        if isinstance(key, str):
            key = key.lower()
        if key in KEYS:
            self.runner.send("steer", KEYS[key])
        elif key in ("1", "2"):
            self.runner.send("assist", "dodge" if key == "1" else "ambush")
        elif key in ("m", "ь"):
            self.runner.send("magnet")
        elif key == "t":
            me = view.world.player(view.my_id)
            self.runner.send("status", not (me is not None and me.status == pb.PLAYING))
        elif key in ("l", "д", "q", "й"):
            self.runner.send("leave")

    def _draw_game(self, view: View) -> None:
        s, w = self.scr, view.world
        s.erase()
        h, wd = s.getmaxyx()
        me = w.player(view.my_id)
        gw, gh = w.config.width, w.config.height
        head = f"Игра «{w.game_name}» {gw}x{gh}"
        if me:
            head += f" · вы: {me.name} · {ROLE[me.role]} · {STATUS[me.status]}"
        if view.phase == "leaving":
            head += " · выходим…"
        self._put(0, 0, head, curses.A_BOLD)
        self._put(1, 0, f"Еда: {len(w.foods)} на поле, цель {w.target_food()} "
                        f"(запас {w.config.food_static} + змей {len(w.snakes)})", curses.A_DIM)

        panel_w = 36 if wd >= 100 else 0
        area_w, area_h = wd - panel_w - 1, h - 5
        vw, vh = max(1, min(gw, area_w // 2)), max(1, min(gh, area_h))
        snake = w.snake_of(view.my_id) if view.my_id else None
        cx, cy = snake.cells[0] if snake else (gw // 2, gh // 2)
        ox, oy = (cx - vw // 2) % gw, (cy - vh // 2) % gh
        cells = {}
        for (x, y) in w.foods:
            cells[(x, y)] = ("● ", curses.color_pair(FOOD_PAIR) | curses.A_BOLD)
        for sn in w.snakes:
            attr = curses.color_pair((sn.player_id - 1) % 6 + 1)
            for i, c in enumerate(sn.cells):
                cells[c] = ("▓▓", attr | curses.A_REVERSE | curses.A_BOLD) if i == 0 else ("██", attr)
        for vy in range(vh):
            for vx in range(vw):
                text, attr = cells.get(((ox + vx) % gw, (oy + vy) % gh), ("· ", curses.A_DIM))
                self._put(3 + vy, vx * 2, text, attr)
        if vw < gw or vh < gh:
            self._put(2, 0, "(поле шире экрана: показан участок вокруг вашей головы)", curses.A_DIM)

        px = wd - panel_w
        if panel_w:
            self._put(3, px, f"{'Игрок':<14}{'Очки':>6} {'Роль':<8}Статус", curses.A_UNDERLINE)
            for i, p in enumerate(sorted(w.players, key=lambda p: (-p.score, p.id))):
                mark = "*" if p.id == view.my_id else " "
                self._put(4 + i, px, f"{mark}{p.name[:13]:<13}{p.score:>6} {ROLE[p.role]:<8}{STATUS[p.status]}",
                          curses.color_pair((p.id - 1) % 6 + 1))
            if view.is_master and view.magnet:
                text = "Магнит: ВКЛ — тянет (M — выключить)" if view.magnet else "Магнит: выкл (M — включить)"
                self._put(12, px, text, curses.A_BOLD)
        controls = "WASD/стрелки · t смотреть/играть · l выйти"
        if me and me.status == pb.PLAYING:
            assist_hint = {"dodge": "1 выкл. автоуклон", "ambush": "2 выкл. засаду"}
            controls = assist_hint.get(view.assist_mode, "1 автоуклон · 2 засада") + " · " + controls
        self._footer(controls + (" · m магнит" if view.is_master else ""))
        s.refresh()


def run(node: Node, default_name: str = "Player") -> None:
    locale.setlocale(locale.LC_ALL, "")

    def main(scr):
        Tui(scr, node, default_name).run()

    curses.wrapper(main)
