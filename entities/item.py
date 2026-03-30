# ─────────────────────────────────────────────────────────────────────────────
#  entities/item.py  –  Items that lie on the ground (wood, stone, food).
#  Pawns pick them up, haul them to stockpiles, or eat them (food).
# ─────────────────────────────────────────────────────────────────────────────
import pygame
from constants import COL, WOOD, STONE, FOOD


class Item:
    """
    A single resource unit lying on the world map.

    Attributes
    ----------
    kind        : str   – one of the WOOD / STONE / FOOD constants
    x, y        : float – world-tile position (top-left of the tile it sits on)
    reserved_by : Pawn  – the pawn that has claimed this item, or None
    """

    def __init__(self, kind: str, x: float, y: float):
        self.kind        = kind
        self.x           = float(x)
        self.y           = float(y)
        self.reserved_by = None   # set by JobSystem when a pawn claims the item

    # ── rendering ─────────────────────────────────────────────────────────────

    def render(self, surf: pygame.Surface, cam, vp: pygame.Rect) -> None:
        """
        Draw a small icon centred on the tile.
        cam  : Camera instance (provides w2s / tpx)
        vp   : viewport pygame.Rect – items outside are skipped
        """
        # Centre of the item in screen space
        sx, sy = cam.w2s(self.x + 0.5, self.y + 0.5)

        # Cheap visibility cull (add a margin so large icons aren't clipped)
        margin = 12
        if not (vp.x - margin < sx < vp.right  + margin and
                vp.y - margin < sy < vp.bottom + margin):
            return

        ts   = cam.tpx()
        half = max(3, ts // 4)

        if self.kind == WOOD:
            self._draw_wood(surf, sx, sy, half)
        elif self.kind == STONE:
            self._draw_stone(surf, sx, sy, half)
        elif self.kind == FOOD:
            self._draw_food(surf, sx, sy, half)

    # ── private shape helpers ─────────────────────────────────────────────────

    @staticmethod
    def _draw_wood(surf: pygame.Surface, sx: int, sy: int, half: int) -> None:
        """Two overlapping log rectangles."""
        c    = COL["ITEM_WOOD"]
        dark = (max(0, c[0] - 55), max(0, c[1] - 40), max(0, c[2] - 20))
        h    = max(2, half // 2)

        # Bottom log (slightly offset for depth)
        r1 = pygame.Rect(sx - half + 2, sy - h + 2, half * 2 - 2, h * 2)
        pygame.draw.rect(surf, dark, r1, border_radius=1)

        # Top log
        r2 = pygame.Rect(sx - half, sy - h, half * 2 - 2, h * 2)
        pygame.draw.rect(surf, c, r2, border_radius=1)

        # End-grain circles
        end_r = max(1, h - 1)
        pygame.draw.circle(surf, dark, (sx - half + end_r, sy), end_r)
        pygame.draw.circle(surf, dark, (sx + half - end_r - 2, sy), end_r)

    @staticmethod
    def _draw_stone(surf: pygame.Surface, sx: int, sy: int, half: int) -> None:
        """A small diamond / nugget shape."""
        c    = COL["ITEM_STONE"]
        dark = (max(0, c[0] - 50), max(0, c[1] - 50), max(0, c[2] - 50))
        hi   = (min(255, c[0] + 40), min(255, c[1] + 40), min(255, c[2] + 40))

        pts = [
            (sx,          sy - half),   # top
            (sx + half,   sy),           # right
            (sx,          sy + half),   # bottom
            (sx - half,   sy),           # left
        ]
        pygame.draw.polygon(surf, c,    pts)
        pygame.draw.polygon(surf, dark, pts, 1)

        # Subtle highlight on top-right facet
        pygame.draw.line(surf, hi,
                         (sx,        sy - half),
                         (sx + half, sy), 1)

    @staticmethod
    def _draw_food(surf: pygame.Surface, sx: int, sy: int, half: int) -> None:
        """A small berry / apple circle with a tiny stem."""
        c    = COL["ITEM_FOOD"]
        dark = (max(0, c[0] - 60), max(0, c[1] - 30), max(0, c[2] - 30))
        hi   = (min(255, c[0] + 50), min(255, c[1] + 50), min(255, c[2] + 50))

        r = max(2, half * 2 // 3)

        # Body
        pygame.draw.circle(surf, c,    (sx, sy), r)
        pygame.draw.circle(surf, dark, (sx, sy), r, 1)

        # Highlight spot
        if r >= 3:
            pygame.draw.circle(surf, hi, (sx - r // 3, sy - r // 3), max(1, r // 3))

        # Stem
        stem_top = (sx, sy - r - max(2, r // 2))
        stem_bot = (sx, sy - r)
        pygame.draw.line(surf, COL["TREE_TRUNK"], stem_bot, stem_top, max(1, r // 4))

    # ── helpers ───────────────────────────────────────────────────────────────

    def __repr__(self) -> str:
        return f"Item({self.kind} @ {self.x:.1f},{self.y:.1f})"
