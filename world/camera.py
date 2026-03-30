# ─────────────────────────────────────────────────────────────────────────────
#  world/camera.py
#  Handles the viewport: world↔screen transforms, panning, zooming.
# ─────────────────────────────────────────────────────────────────────────────
import pygame
from constants import TILE_SIZE, CAM_SPEED, ZOOM_LEVELS, DEFAULT_ZOOM


class Camera:
    """
    Tracks a floating-point world position (self.x, self.y) that represents
    the top-left corner of the viewport in *tile* coordinates.
    All rendering code converts via w2s(); mouse input converts via s2w/s2t().
    """

    def __init__(self, world_w: int, world_h: int, viewport: pygame.Rect):
        self.world_w  = world_w
        self.world_h  = world_h
        self.viewport = viewport          # screen rect the game world is drawn into

        self._zoom_i  = DEFAULT_ZOOM
        self.zoom     = ZOOM_LEVELS[self._zoom_i]

        # Start centred on the world
        tp     = TILE_SIZE * self.zoom
        self.x = world_w / 2.0 - viewport.width  / (2.0 * tp)
        self.y = world_h / 2.0 - viewport.height / (2.0 * tp)
        self._clamp()

    # ── coordinate helpers ────────────────────────────────────────────────────

    def w2s(self, wx: float, wy: float) -> tuple[int, int]:
        """World tile position → absolute screen pixel."""
        tp = TILE_SIZE * self.zoom
        return (
            int(self.viewport.x + (wx - self.x) * tp),
            int(self.viewport.y + (wy - self.y) * tp),
        )

    def s2w(self, sx: float, sy: float) -> tuple[float, float]:
        """Screen pixel → world tile position (float)."""
        tp = TILE_SIZE * self.zoom
        return (
            (sx - self.viewport.x) / tp + self.x,
            (sy - self.viewport.y) / tp + self.y,
        )

    def s2t(self, sx: float, sy: float) -> tuple[int, int]:
        """Screen pixel → tile coordinate (int, floored)."""
        wx, wy = self.s2w(sx, sy)
        return int(wx), int(wy)

    def tpx(self) -> int:
        """Current tile size in screen pixels."""
        return max(1, int(TILE_SIZE * self.zoom))

    # ── visible tile range ────────────────────────────────────────────────────

    def visible_tiles(self) -> tuple[int, int, int, int]:
        """
        Returns (x0, y0, x1, y1) — the inclusive range of tile indices
        that are (at least partially) visible in the viewport.
        Add a 1-tile border so objects at the edge are never clipped early.
        """
        tp = TILE_SIZE * self.zoom
        x0 = max(0, int(self.x) - 1)
        y0 = max(0, int(self.y) - 1)
        x1 = min(self.world_w, int(self.x + self.viewport.width  / tp) + 2)
        y1 = min(self.world_h, int(self.y + self.viewport.height / tp) + 2)
        return x0, y0, x1, y1

    # ── movement & zoom ───────────────────────────────────────────────────────

    def pan(self, dx: float, dy: float, dt: float) -> None:
        """
        Move the camera by (dx, dy) direction vector (expected –1/0/+1).
        Speed scales inversely with zoom so panning always feels responsive.
        """
        speed   = CAM_SPEED / self.zoom
        self.x += dx * speed * dt
        self.y += dy * speed * dt
        self._clamp()

    def zoom_by(self, delta: int) -> None:
        """
        Change zoom level by +delta or -delta steps through ZOOM_LEVELS.
        Keeps the world centre of the viewport stable after zooming.
        """
        # Remember the world-space centre before zoom
        cx = self.x + self.viewport.width  / (2.0 * TILE_SIZE * self.zoom)
        cy = self.y + self.viewport.height / (2.0 * TILE_SIZE * self.zoom)

        self._zoom_i = max(0, min(len(ZOOM_LEVELS) - 1, self._zoom_i + delta))
        self.zoom    = ZOOM_LEVELS[self._zoom_i]

        # Recentre on the same world point
        tp     = TILE_SIZE * self.zoom
        self.x = cx - self.viewport.width  / (2.0 * tp)
        self.y = cy - self.viewport.height / (2.0 * tp)
        self._clamp()

    def center_on(self, wx: float, wy: float) -> None:
        """Snap the viewport so that world position (wx, wy) is centred."""
        tp     = TILE_SIZE * self.zoom
        self.x = wx - self.viewport.width  / (2.0 * tp)
        self.y = wy - self.viewport.height / (2.0 * tp)
        self._clamp()

    # ── internal ──────────────────────────────────────────────────────────────

    def _clamp(self) -> None:
        """Keep the camera inside the world boundaries."""
        tp    = TILE_SIZE * self.zoom
        max_x = max(0.0, self.world_w - self.viewport.width  / tp)
        max_y = max(0.0, self.world_h - self.viewport.height / tp)
        self.x = max(0.0, min(max_x, self.x))
        self.y = max(0.0, min(max_y, self.y))
