# ─────────────────────────────────────────────────────────────────────────────
#  world/world.py
#  Procedural generation, A* pathfinding, tile / item queries, and rendering.
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations

import heapq
import math
import random
from typing import TYPE_CHECKING

import pygame

from constants import (
    COL,
    FOOD,
    STONE,
    TILE_SIZE,
    WOOD,
    WORLD_HEIGHT,
    WORLD_WIDTH,
    JOB_CHOP,
    JOB_MINE,
    JOB_HARVEST,
)
from world.tile import Designation, Terrain, Tile, TileObj

if TYPE_CHECKING:
    from entities.item import Item
    from world.camera import Camera


# ─────────────────────────────────────────────────────────────────────────────
#  World
# ─────────────────────────────────────────────────────────────────────────────

class World:
    """
    The game world: a 2-D grid of Tile objects plus a flat list of Items.

    Generation pipeline
    -------------------
    1.  Bilinear-interpolated value noise  → base terrain (grass/dirt/stone/sand)
    2.  Cellular-automata smoothing        → coherent water lakes
    3.  Tree scatter on grass (away from water)
    4.  Boulder clusters on stone / dirt
    5.  Berry-bush scatter on grass
    6.  Clear a safe spawn area in the centre
    """

    def __init__(
        self,
        w: int = WORLD_WIDTH,
        h: int = WORLD_HEIGHT,
        seed: int | None = None,
    ) -> None:
        self.w     = w
        self.h     = h
        self.tiles: list[list[Tile]] = [
            [Tile() for _ in range(h)] for _ in range(w)
        ]
        self.items: list[Item] = []

        # Stockpile bookkeeping
        self.stockpile_cells: set[tuple[int, int]] = set()

        rng = random.Random(seed if seed is not None else random.randint(0, 2**31))
        self._generate(rng)

    # ══════════════════════════════════════════════════════════════════════════
    #  Procedural Generation
    # ══════════════════════════════════════════════════════════════════════════

    def _generate(self, rng: random.Random) -> None:
        w, h = self.w, self.h

        # ── Step 1: value noise via bilinear interpolation ────────────────────
        scale = 8                               # coarse grid cell size in tiles
        cw    = w // scale + 2
        ch    = h // scale + 2
        coarse = [[rng.random() for _ in range(ch)] for _ in range(cw)]

        for x in range(w):
            for y in range(h):
                fx, fy = x / scale, y / scale
                ix, iy = int(fx), int(fy)
                tx, ty = fx - ix, fy - iy

                # bilinear blend of the four surrounding coarse samples
                v = (
                    coarse[ix    ][iy    ] * (1 - tx) * (1 - ty)
                    + coarse[ix + 1][iy    ] *      tx  * (1 - ty)
                    + coarse[ix    ][iy + 1] * (1 - tx) *      ty
                    + coarse[ix + 1][iy + 1] *      tx  *      ty
                )

                tile     = self.tiles[x][y]
                tile.var = rng.randint(0, 3)

                if v < 0.18:
                    tile.terrain = Terrain.WATER
                    tile.var     = rng.randint(0, 1)
                elif v < 0.30:
                    tile.terrain = Terrain.SAND
                elif v < 0.56:
                    tile.terrain = Terrain.GRASS
                elif v < 0.76:
                    tile.terrain = Terrain.DIRT
                else:
                    tile.terrain = Terrain.STONE
                    tile.var     = rng.randint(0, 1)

        # ── Step 2: CA smoothing – turn isolated water/land into coherent lakes ─
        for _ in range(2):
            water_count = [
                [0] * h for _ in range(w)
            ]
            for x in range(w):
                for y in range(h):
                    for dx, dy in (
                        (-1, 0), (1, 0), (0, -1), (0, 1),
                        (-1, -1), (1, -1), (-1, 1), (1, 1),
                    ):
                        nx, ny = x + dx, y + dy
                        if 0 <= nx < w and 0 <= ny < h:
                            if self.tiles[nx][ny].terrain == Terrain.WATER:
                                water_count[x][y] += 1

            for x in range(w):
                for y in range(h):
                    t = self.tiles[x][y]
                    if water_count[x][y] >= 5:
                        t.terrain = Terrain.WATER
                    elif water_count[x][y] == 0 and t.terrain == Terrain.WATER:
                        t.terrain = Terrain.DIRT

        # ── Step 3: Trees on grass, avoiding water adjacency ──────────────────
        for x in range(w):
            for y in range(h):
                t = self.tiles[x][y]
                if t.terrain != Terrain.GRASS:
                    continue
                if rng.random() > 0.14:
                    continue
                near_water = any(
                    0 <= x + dx < w
                    and 0 <= y + dy < h
                    and self.tiles[x + dx][y + dy].terrain == Terrain.WATER
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                )
                if not near_water:
                    t.obj = TileObj.TREE

        # ── Step 4: Boulder clusters on stone / dirt ──────────────────────────
        num_clusters = rng.randint(8, 18)
        for _ in range(num_clusters):
            cx = rng.randint(4, w - 4)
            cy = rng.randint(4, h - 4)
            if self.tiles[cx][cy].terrain == Terrain.WATER:
                continue
            cluster_size = rng.randint(4, 14)
            for _ in range(cluster_size):
                bx = max(0, min(w - 1, cx + rng.randint(-4, 4)))
                by = max(0, min(h - 1, cy + rng.randint(-4, 4)))
                t  = self.tiles[bx][by]
                if t.terrain != Terrain.WATER and t.obj == TileObj.NONE:
                    t.obj = TileObj.BOULDER

        # ── Step 5: Berry bushes – sparse on grass ────────────────────────────
        for x in range(w):
            for y in range(h):
                t = self.tiles[x][y]
                if (
                    t.terrain == Terrain.GRASS
                    and t.obj  == TileObj.NONE
                    and rng.random() < 0.018
                ):
                    t.obj = TileObj.BUSH

        # ── Step 6: Clear spawn area in the centre ────────────────────────────
        cx, cy = w // 2, h // 2
        for dx in range(-7, 8):
            for dy in range(-7, 8):
                tx, ty = cx + dx, cy + dy
                if not (0 <= tx < w and 0 <= ty < h):
                    continue
                t = self.tiles[tx][ty]
                t.obj = TileObj.NONE
                if t.terrain != Terrain.WATER:
                    if abs(dx) + abs(dy) < 9:
                        t.terrain = Terrain.GRASS

    # ══════════════════════════════════════════════════════════════════════════
    #  Tile access
    # ══════════════════════════════════════════════════════════════════════════

    def get(self, x: int, y: int) -> Tile | None:
        """Return the Tile at (x, y), or None if out of bounds."""
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.tiles[x][y]
        return None

    def passable(self, x: int, y: int) -> bool:
        t = self.get(x, y)
        return t is not None and t.passable

    # ══════════════════════════════════════════════════════════════════════════
    #  Item queries
    # ══════════════════════════════════════════════════════════════════════════

    def nearest_item(
        self,
        wx: float,
        wy: float,
        kind: str,
        *,
        exclude_reserved: bool = False,
    ) -> "Item | None":
        """Return the closest item of the given kind, or None."""
        best      = None
        best_dist = math.inf
        for it in self.items:
            if it.kind != kind:
                continue
            if exclude_reserved and it.reserved_by is not None:
                continue
            d = abs(it.x - wx) + abs(it.y - wy)
            if d < best_dist:
                best_dist = d
                best      = it
        return best

    def nearest_unhauled_item(self, wx: float, wy: float) -> "Item | None":
        """
        Return the closest item that:
        • is NOT food
        • has NOT been reserved by another pawn
        • is NOT already sitting inside a stockpile cell
        """
        best      = None
        best_dist = math.inf
        for it in self.items:
            if it.kind == FOOD:
                continue
            if it.reserved_by is not None:
                continue
            if (int(it.x), int(it.y)) in self.stockpile_cells:
                continue
            d = abs(it.x - wx) + abs(it.y - wy)
            if d < best_dist:
                best_dist = d
                best      = it
        return best

    def count_items(self, kind: str, *, in_stockpile_only: bool = False) -> int:
        """Count items of the given kind (optionally restricted to stockpile tiles)."""
        total = 0
        for it in self.items:
            if it.kind != kind:
                continue
            if in_stockpile_only and (int(it.x), int(it.y)) not in self.stockpile_cells:
                continue
            total += 1
        return total

    # ══════════════════════════════════════════════════════════════════════════
    #  Stockpile helpers
    # ══════════════════════════════════════════════════════════════════════════

    def has_stockpile(self) -> bool:
        return bool(self.stockpile_cells)

    def add_stockpile(self, tx: int, ty: int, tw: int, th: int) -> None:
        """Designate a rectangle of tiles as a stockpile zone."""
        for x in range(tx, tx + tw):
            for y in range(ty, ty + th):
                t = self.get(x, y)
                if t is None or t.terrain == Terrain.WATER:
                    continue
                t.obj          = TileObj.NONE
                t.is_stockpile = True
                self.stockpile_cells.add((x, y))

    def free_stockpile_spot(
        self,
        near_x: int,
        near_y: int,
    ) -> tuple[int, int] | None:
        """
        Return the nearest free stockpile cell (no item currently occupying it).
        A cell is considered occupied if ANY item's floored position matches it.
        """
        occupied = {
            (int(it.x), int(it.y))
            for it in self.items
        }
        cells = sorted(
            self.stockpile_cells,
            key=lambda c: abs(c[0] - near_x) + abs(c[1] - near_y),
        )
        for c in cells:
            if c not in occupied:
                return c
        return None

    # ══════════════════════════════════════════════════════════════════════════
    #  Pathfinding  (A*)
    # ══════════════════════════════════════════════════════════════════════════

    def find_path(
        self,
        start: tuple[int, int],
        goal: tuple[int, int],
        *,
        allow_adjacent_to_impassable: bool = True,
    ) -> list[tuple[int, int]] | None:
        """
        A* search from *start* to *goal* (both in integer tile coordinates).

        Returns
        -------
        list of (x, y) tuples from the tile *after* start to the goal tile,
        or an empty list if start == goal,
        or None if no path exists (or was not found within the iteration cap).

        If the goal tile is impassable (e.g. a tree or boulder) and
        *allow_adjacent_to_impassable* is True, the search automatically
        redirects to the nearest passable neighbour of the goal.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]),  int(goal[1])

        if (sx, sy) == (gx, gy):
            return []

        # If goal is blocked, try to route to an adjacent passable cell
        if not self.passable(gx, gy):
            if not allow_adjacent_to_impassable:
                return None
            neighbours = self._adjacent_passable(gx, gy)
            if not neighbours:
                return None
            # Pick the neighbour closest to the pawn
            gx, gy = min(
                neighbours,
                key=lambda p: abs(p[0] - sx) + abs(p[1] - sy),
            )

        # ── A* ────────────────────────────────────────────────────────────────
        #  open_set entries: (f_score, x, y)
        open_set: list[tuple[float, int, int]] = []
        heapq.heappush(open_set, (0.0, sx, sy))

        came_from: dict[tuple[int, int], tuple[int, int]] = {}
        g_score: dict[tuple[int, int], float] = {(sx, sy): 0.0}

        iterations = 0
        MAX_ITER   = 4_000      # hard cap to avoid freeze on huge worlds

        while open_set and iterations < MAX_ITER:
            iterations += 1
            _, cx, cy = heapq.heappop(open_set)

            if (cx, cy) == (gx, gy):
                # Reconstruct path
                path: list[tuple[int, int]] = []
                cur = (cx, cy)
                while cur in came_from:
                    path.append(cur)
                    cur = came_from[cur]
                path.reverse()
                return path

            for dx, dy in (
                (-1,  0), (1,  0), (0, -1), (0,  1),   # cardinal
                (-1, -1), (1, -1), (-1, 1), (1,  1),   # diagonal
            ):
                nx, ny = cx + dx, cy + dy

                # Allow stepping onto the goal even if impassable
                # (pawn will stand adjacent and reach in); skip everything else
                if not self.passable(nx, ny) and (nx, ny) != (gx, gy):
                    continue

                # Diagonal moves cost √2 ≈ 1.414 to discourage unnecessary
                # diagonal paths through tight corridors
                step_cost = 1.0 if (dx == 0 or dy == 0) else 1.414
                new_g     = g_score[(cx, cy)] + step_cost

                if new_g < g_score.get((nx, ny), math.inf):
                    came_from[(nx, ny)] = (cx, cy)
                    g_score[(nx, ny)]   = new_g
                    h = abs(nx - gx) + abs(ny - gy)     # Manhattan heuristic
                    heapq.heappush(open_set, (new_g + h, nx, ny))

        return None     # path not found within iteration cap

    def _adjacent_passable(
        self,
        x: int,
        y: int,
    ) -> list[tuple[int, int]]:
        """Return all passable tiles that are orthogonally or diagonally adjacent to (x, y)."""
        result = []
        for dx, dy in (
            (-1,  0), (1,  0), (0, -1), (0,  1),
            (-1, -1), (1, -1), (-1, 1), (1,  1),
        ):
            nx, ny = x + dx, y + dy
            if self.passable(nx, ny):
                result.append((nx, ny))
        return result

    # ══════════════════════════════════════════════════════════════════════════
    #  Rendering
    # ══════════════════════════════════════════════════════════════════════════

    def render(
        self,
        surf: pygame.Surface,
        cam:  "Camera",
        vp:   pygame.Rect,
    ) -> None:
        """
        Draw all visible tiles (terrain + objects + designations + stockpile).
        Clips rendering to *vp* so nothing bleeds into the HUD panels.
        """
        x0, y0, x1, y1 = cam.visible_tiles()
        ts = cam.tpx()

        surf.set_clip(vp)

        for x in range(x0, x1):
            for y in range(y0, y1):
                sx, sy = cam.w2s(x, y)
                t      = self.tiles[x][y]

                # ── Terrain ───────────────────────────────────────────────────
                c = self._terrain_color(t)
                pygame.draw.rect(surf, c, (sx, sy, ts + 1, ts + 1))

                # ── Stockpile tint ────────────────────────────────────────────
                if t.is_stockpile:
                    if ts >= 4:
                        ov = pygame.Surface((ts, ts), pygame.SRCALPHA)
                        ov.fill((*COL["STOCKPILE"], 50))
                        surf.blit(ov, (sx, sy))
                    pygame.draw.rect(
                        surf, COL["STOCKPILE"], (sx, sy, ts, ts), 1
                    )

                # ── World objects ─────────────────────────────────────────────
                if   t.obj == TileObj.TREE:    self._draw_tree   (surf, sx, sy, ts, t.designation)
                elif t.obj == TileObj.BOULDER: self._draw_boulder(surf, sx, sy, ts, t.designation)
                elif t.obj == TileObj.BUSH:    self._draw_bush   (surf, sx, sy, ts, t.designation)

        surf.set_clip(None)

    # ── terrain colour lookup ─────────────────────────────────────────────────

    @staticmethod
    def _terrain_color(t: Tile) -> tuple[int, int, int]:
        if t.terrain == Terrain.GRASS:
            return COL["GRASS"] if t.var % 2 == 0 else COL["GRASS2"]
        if t.terrain == Terrain.DIRT:
            return COL["DIRT"]
        if t.terrain == Terrain.WATER:
            return COL["WATER"] if t.var == 0 else COL["WATER2"]
        if t.terrain == Terrain.STONE:
            return COL["STONE"] if t.var == 0 else COL["STONE2"]
        return COL["SAND"]     # Terrain.SAND

    # ── object drawing helpers ────────────────────────────────────────────────

    @staticmethod
    def _draw_tree(
        surf: pygame.Surface,
        sx: int, sy: int,
        ts: int,
        des: Designation,
    ) -> None:
        if ts < 4:
            pygame.draw.rect(surf, COL["TREE_TOP"], (sx, sy, ts, ts))
            return

        cx = sx + ts // 2
        cy = sy + ts // 2

        # Trunk
        tw = max(3, ts // 5)
        th = max(4, ts // 3)
        pygame.draw.rect(
            surf, COL["TREE_TRUNK"],
            (cx - tw // 2, cy + ts // 8, tw, th),
        )

        # Shadow layer (gives depth)
        r = max(5, ts * 5 // 12)
        pygame.draw.circle(surf, COL["TREE_TOP2"], (cx, cy - ts // 12 + 1), r)
        # Main canopy
        pygame.draw.circle(surf, COL["TREE_TOP"],  (cx, cy - ts // 12),     r)

        # Designation X mark
        if des == Designation.CHOP:
            c = COL["DES_CHOP"]
            pygame.draw.line(surf, c, (sx + 2, sy + 2), (sx + ts - 3, sy + ts - 3), 2)
            pygame.draw.line(surf, c, (sx + ts - 3, sy + 2), (sx + 2, sy + ts - 3), 2)

    @staticmethod
    def _draw_boulder(
        surf: pygame.Surface,
        sx: int, sy: int,
        ts: int,
        des: Designation,
    ) -> None:
        if ts < 4:
            pygame.draw.rect(surf, COL["BOULDER"], (sx, sy, ts, ts))
            return

        cx, cy = sx + ts // 2, sy + ts // 2
        w2     = max(4, ts * 3 // 8)
        h2     = max(3, ts // 3)
        dark   = (80, 80, 92)

        # Irregular polygon mimicking a chunky rock
        pts = [
            (cx - w2 + w2 // 3, cy - h2),
            (cx + w2 - w2 // 4, cy - h2 // 2),
            (cx + w2,           cy + h2 // 3),
            (cx - w2 // 4,      cy + h2),
            (cx - w2,           cy),
        ]
        pygame.draw.polygon(surf, COL["BOULDER"], pts)
        pygame.draw.polygon(surf, dark,           pts, 1)

        # Highlight edge (top-left lit face)
        if ts >= 8:
            pygame.draw.line(
                surf, COL["BOULDER_HI"],
                (cx - w2 + w2 // 3, cy - h2),
                (cx + w2 - w2 // 4, cy - h2 // 2),
                1,
            )

        # Designation X mark
        if des == Designation.MINE:
            c = COL["DES_MINE"]
            pygame.draw.line(surf, c, (sx + 2, sy + 2), (sx + ts - 3, sy + ts - 3), 2)
            pygame.draw.line(surf, c, (sx + ts - 3, sy + 2), (sx + 2, sy + ts - 3), 2)

    @staticmethod
    def _draw_bush(
        surf: pygame.Surface,
        sx: int, sy: int,
        ts: int,
        des: Designation,
    ) -> None:
        if ts < 4:
            pygame.draw.rect(surf, COL["BUSH"], (sx, sy, ts, ts))
            return

        cx = sx + ts // 2
        cy = sy + ts // 2
        r  = max(3, ts // 3)

        # Body
        pygame.draw.circle(surf, COL["BUSH"], (cx, cy), r)

        # Berries
        for bx, by in ((0.4, -0.2), (-0.35, 0.15), (0.05, 0.45)):
            pygame.draw.circle(
                surf, COL["BERRY"],
                (cx + int(bx * r), cy + int(by * r)),
                max(2, r // 3),
            )

        # Designation border
        if des == Designation.HARVEST:
            pygame.draw.rect(
                surf, COL["DES_HARVEST"], (sx + 1, sy + 1, ts - 2, ts - 2), 1
            )

    # ══════════════════════════════════════════════════════════════════════════
    #  Debug helpers
    # ══════════════════════════════════════════════════════════════════════════

    def __repr__(self) -> str:
        trees   = sum(
            1 for col in self.tiles for t in col if t.obj == TileObj.TREE
        )
        boulders = sum(
            1 for col in self.tiles for t in col if t.obj == TileObj.BOULDER
        )
        return (
            f"World({self.w}×{self.h}, "
            f"trees={trees}, boulders={boulders}, items={len(self.items)}, "
            f"stockpile_cells={len(self.stockpile_cells)})"
        )
