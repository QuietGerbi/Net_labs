from __future__ import annotations

from collections import deque

from .model import DIRECTION_VECTORS, Snake, World
from .rules import neighbor, occupied_cells


def choose_direction(world: World, snake: Snake, course: int, mode: str) -> int:
    w, h = world.config.width, world.config.height
    occupied = occupied_cells(world)
    threats = set()
    cutoffs = set()
    for other in world.snakes:
        if other.player_id == snake.player_id:
            continue
        for direction in DIRECTION_VECTORS:
            cell = neighbor(other.head, direction, w, h)
            if cell != other.cells[1]:
                threats.add(cell)
        ahead = neighbor(other.head, other.direction, w, h)
        if ahead not in occupied:
            cutoffs.add(neighbor(ahead, other.direction, w, h))

    moves = {d: neighbor(snake.head, d, w, h) for d in DIRECTION_VECTORS}
    blocked = occupied | threats
    safe = {d: cell for d, cell in moves.items() if cell not in blocked}
    if mode == "ambush":
        # Occupy the opponent's projected second step, leaving a way out for our head.
        for direction, cell in safe.items():
            if cell in cutoffs and any(neighbor(cell, d, w, h) not in blocked
                                       for d in DIRECTION_VECTORS):
                return direction
        return course

    if course in safe:
        return course
    # A possible head-on collision is preferable to a certain body collision.
    choices = safe or {d: cell for d, cell in moves.items() if cell not in occupied}
    if not choices or course in choices:
        return course

    def room(direction: int) -> int:
        start = choices[direction]
        seen = {start}
        queue = deque([start])
        # Enough room for several turns; cap the search on large open boards.
        while queue and len(seen) < 64:
            cell = queue.popleft()
            for d in DIRECTION_VECTORS:
                nxt = neighbor(cell, d, w, h)
                if nxt not in blocked and nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        return min(len(seen), 64)

    return max(choices, key=lambda d: (room(d), d == snake.direction))
