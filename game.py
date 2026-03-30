# ─────────────────────────────────────────────────────────────────────────────
#  game.py
#  Main Game class: initialisation, event handling, update, rendering.
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations

import math
import sys

import pygame

from constants import (
    COL,
    DEFAULT_SPEED,
    FPS,
    HUD_BOTTOM,
    HUD_RIGHT,
    HUD_TOP,
    JOB_CHOP,
    JOB_HARVEST,
    JOB_MINE,
    MODE_CANCEL,
    MODE_CHOP,
    MODE_MINE,
    MODE_SELECT,
    MODE_STOCKPILE,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SPEEDS,
    TITLE,
)
from entities.pawn import Pawn
from systems.job_system import Job, JobSystem
from ui.hud import HUD
from world.camera import Camera
from world.tile import Designation, TileObj
from world.world import World

# ── Viewport rect ─────────────────────────────────────────────────────────────
#  The area of the screen where the game world is actually drawn.
#  Everything outside this rect belongs to HUD panels.
_VIEWPORT = pygame.Rect(
    0,
    HUD_TOP,
    SCREEN_WIDTH - HUD_RIGHT,
    SCREEN_HEIGHT - HUD_TOP - HUD_BOTTOM,
)

# Starting colonist names (in order)
_START_NAMES = ["Bogdan", "Miroslav", "Vladislav", "Svetlana", "Tatiana"]

# Offsets from world centre for the five starting pawns
_START_OFFSETS = [(-2, -1), (-1, 1), (0, -2), (1, 1), (2, -1)]


class Game:
    """
    Central game object.  Owns all top-level state and coordinates
    the subsystems (World, Camera, JobSystem, HUD, Pawns).

    Call ``run()`` to start the main loop.
    """

    def __init__(self) -> None:
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption(TITLE)
        self.clock = pygame.time.Clock()

        # ── Core subsystems ───────────────────────────────────────────────
        self.world  = World()
        self.camera = Camera(self.world.w, self.world.h, _VIEWPORT)
        self.js     = JobSystem()
        self.hud    = HUD(SCREEN_WIDTH, SCREEN_HEIGHT)

        # ── Game state ────────────────────────────────────────────────────
        self.pawns:         list[Pawn] = []
        self.selected_pawn: Pawn | None = None

        self.mode:      str   = MODE_SELECT
        self.paused:    bool  = False
        self.speed_idx: int   = DEFAULT_SPEED

        # In-game time in *minutes* (starts at 7:00 AM day 1 = 420 min)
        self.time: float = 420.0

        # ── Drag-to-designate state ───────────────────────────────────────
        #  _drag_start: screen pixel where the current LMB drag began
        #  _drag_mode : the tool mode active when the drag started
        self._drag_start: tuple[int, int] | None = None
        self._drag_mode:  str | None             = None

        # ── Initialise world & pawns ──────────────────────────────────────
        self._spawn_pawns()
        self.camera.center_on(self.world.w / 2.0, self.world.h / 2.0)

    # ══════════════════════════════════════════════════════════════════════════
    #  Initialisation helpers
    # ══════════════════════════════════════════════════════════════════════════

    def _spawn_pawns(self) -> None:
        cx, cy = self.world.w // 2, self.world.h // 2
        for i, (dx, dy) in enumerate(_START_OFFSETS):
            name = _START_NAMES[i] if i < len(_START_NAMES) else None
            self.pawns.append(Pawn(cx + dx, cy + dy, name))

    # ══════════════════════════════════════════════════════════════════════════
    #  Main loop
    # ══════════════════════════════════════════════════════════════════════════

    def run(self) -> None:
        """Enter the blocking game loop.  Returns only when the window closes."""
        while True:
            real_dt = self.clock.tick(FPS) / 1000.0
            # Cap delta to avoid the "spiral of death" after a hiccup
            real_dt = min(real_dt, 0.05)

            self._handle_events(real_dt)

            # game-scaled delta used by needs / work timers
            spd     = 0.0 if self.paused else SPEEDS[self.speed_idx]
            game_dt = real_dt * spd

            self.time += game_dt / 60.0   # convert game-seconds → game-minutes

            for pawn in self.pawns:
                pawn.update(game_dt, real_dt if not self.paused else 0.0,
                            self.world, self.js)

            self._draw()
            pygame.display.flip()

    # ══════════════════════════════════════════════════════════════════════════
    #  Event handling
    # ══════════════════════════════════════════════════════════════════════════

    def _handle_events(self, real_dt: float) -> None:
        # Continuous keyboard input for camera panning
        keys = pygame.key.get_pressed()
        dx = int(keys[pygame.K_d] or keys[pygame.K_RIGHT]) \
           - int(keys[pygame.K_a] or keys[pygame.K_LEFT])
        dy = int(keys[pygame.K_s] or keys[pygame.K_DOWN]) \
           - int(keys[pygame.K_w] or keys[pygame.K_UP])
        if dx or dy:
            self.camera.pan(dx, dy, real_dt)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

            elif event.type == pygame.KEYDOWN:
                self._on_keydown(event.key)

            elif event.type == pygame.MOUSEWHEEL:
                # Only zoom when the pointer is over the viewport
                mx, my = pygame.mouse.get_pos()
                if _VIEWPORT.collidepoint(mx, my):
                    self.camera.zoom_by(event.y)

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    self._on_lmb_down(event.pos)
                elif event.button == 3:
                    # Right-click: deselect pawn
                    self._deselect_pawn()

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    self._on_lmb_up(event.pos)

    # ── Keyboard ──────────────────────────────────────────────────────────────

    def _on_keydown(self, key: int) -> None:
        if key == pygame.K_SPACE:
            self.paused = not self.paused

        # Speed keys 1–5
        elif key == pygame.K_1: self.speed_idx = 0
        elif key == pygame.K_2: self.speed_idx = 1
        elif key == pygame.K_3: self.speed_idx = 2
        elif key == pygame.K_4: self.speed_idx = 3
        elif key == pygame.K_5: self.speed_idx = 4

        # Tool shortcuts
        elif key == pygame.K_c: self.mode = MODE_CHOP
        elif key == pygame.K_m: self.mode = MODE_MINE
        elif key == pygame.K_z: self.mode = MODE_STOCKPILE
        elif key == pygame.K_x: self.mode = MODE_CANCEL

        # S = select (only when no modifier is held, to avoid clashing with pan)
        elif key == pygame.K_s and not (
            pygame.key.get_mods() & (pygame.KMOD_CTRL | pygame.KMOD_ALT)
        ):
            self.mode = MODE_SELECT

        elif key == pygame.K_ESCAPE:
            if self.selected_pawn is not None:
                self._deselect_pawn()
            else:
                self.mode = MODE_SELECT

        # F – follow selected pawn (centre camera on them)
        elif key == pygame.K_f:
            if self.selected_pawn is not None:
                self.camera.center_on(
                    self.selected_pawn.x, self.selected_pawn.y
                )

    # ── Mouse button down ─────────────────────────────────────────────────────

    def _on_lmb_down(self, pos: tuple[int, int]) -> None:
        # Did the player click a toolbar button?
        btn_mode = self.hud.hit_button(pos)
        if btn_mode is not None:
            self.mode = btn_mode
            return

        # Did the player click anywhere else in the HUD?
        if self.hud.in_hud(pos):
            return

        # Click is inside the viewport → begin a drag
        if _VIEWPORT.collidepoint(pos):
            self._drag_start = pos
            self._drag_mode  = self.mode

    # ── Mouse button up (commit drag) ─────────────────────────────────────────

    def _on_lmb_up(self, pos: tuple[int, int]) -> None:
        if self._drag_start is None:
            return

        start            = self._drag_start
        self._drag_start = None

        # Ignore drags that ended inside HUD panels
        if self.hud.in_hud(pos) and self.hud.in_hud(start):
            return

        # Clamp the release point to the viewport
        end = (
            max(_VIEWPORT.x, min(_VIEWPORT.right  - 1, pos[0])),
            max(_VIEWPORT.y, min(_VIEWPORT.bottom - 1, pos[1])),
        )

        # Convert both corners to tile coordinates
        tx0, ty0 = self.camera.s2t(*start)
        tx1, ty1 = self.camera.s2t(*end)
        x0, x1   = min(tx0, tx1), max(tx0, tx1)
        y0, y1   = min(ty0, ty1), max(ty0, ty1)
        is_click = (x0 == x1 and y0 == y1)

        mode = self._drag_mode or self.mode

        if   mode == MODE_SELECT:    self._action_select   (x0, y0, is_click, pos)
        elif mode == MODE_CHOP:      self._action_designate(x0, y0, x1, y1, JOB_CHOP,
                                                            TileObj.TREE,    Designation.CHOP)
        elif mode == MODE_MINE:      self._action_designate(x0, y0, x1, y1, JOB_MINE,
                                                            TileObj.BOULDER, Designation.MINE)
        elif mode == MODE_STOCKPILE: self._action_stockpile(x0, y0, x1, y1)
        elif mode == MODE_CANCEL:    self._action_cancel   (x0, y0, x1, y1)

    # ══════════════════════════════════════════════════════════════════════════
    #  Action handlers
    # ══════════════════════════════════════════════════════════════════════════

    def _action_select(
        self,
        tx: int, ty: int,
        is_click: bool,
        screen_pos: tuple[int, int],
    ) -> None:
        """Select a pawn under the cursor, or harvest a bush, or deselect."""
        if not is_click:
            return   # drag-select not implemented yet – treat as no-op

        # Convert screen pos to world float for proximity test
        wx, wy = self.camera.s2w(*screen_pos)

        # ── Try to click a pawn ───────────────────────────────────────────
        ts   = self.camera.tpx()
        radius = max(0.6, (ts * 3 / 8) / (ts))   # ~0.75 tile radius in world units
        for pawn in self.pawns:
            if math.hypot(pawn.x - wx, pawn.y - wy) < radius:
                self._select_pawn(pawn)
                return

        # ── Click on a berry bush → quick-harvest ────────────────────────
        tile = self.world.get(tx, ty)
        if tile and tile.has_bush and tile.designation == Designation.NONE:
            tile.designation = Designation.HARVEST
            adj = self.world._adjacent_passable(tx, ty)
            wp  = adj[0] if adj else (tx, ty)
            job = Job(JOB_HARVEST, (tx, ty), wp)
            self.js.post(job)
            return

        # ── Nothing hit → deselect ────────────────────────────────────────
        self._deselect_pawn()

    def _action_designate(
        self,
        x0: int, y0: int,
        x1: int, y1: int,
        job_kind: str,
        required_obj: TileObj,
        des: Designation,
    ) -> None:
        """
        Mark every tile in the rectangle that has the right object type,
        and post a job to the queue for each one.
        """
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                tile = self.world.get(x, y)
                if tile is None:
                    continue
                if tile.obj != required_obj:
                    continue
                if tile.designation != Designation.NONE:
                    continue  # already designated

                tile.designation = des

                # Find the best adjacent tile for the pawn to stand on
                adj = self.world._adjacent_passable(x, y)
                wp  = adj[0] if adj else (x, y)

                job = Job(job_kind, (x, y), wp)
                self.js.post(job)

    def _action_stockpile(
        self,
        x0: int, y0: int,
        x1: int, y1: int,
    ) -> None:
        """Designate the dragged rectangle as a stockpile zone."""
        w = x1 - x0 + 1
        h = y1 - y0 + 1
        self.world.add_stockpile(x0, y0, w, h)

    def _action_cancel(
        self,
        x0: int, y0: int,
        x1: int, y1: int,
    ) -> None:
        """Remove designations and cancel queued jobs in the rectangle."""
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                tile = self.world.get(x, y)
                if tile and tile.designation != Designation.NONE:
                    self.js.cancel_at(x, y)
                    tile.designation = Designation.NONE

    # ── Pawn selection helpers ────────────────────────────────────────────────

    def _select_pawn(self, pawn: Pawn) -> None:
        self._deselect_pawn()
        pawn.selected      = True
        self.selected_pawn = pawn

    def _deselect_pawn(self) -> None:
        if self.selected_pawn is not None:
            self.selected_pawn.selected = False
            self.selected_pawn = None

    # ══════════════════════════════════════════════════════════════════════════
    #  Rendering
    # ══════════════════════════════════════════════════════════════════════════

    def _draw(self) -> None:
        self.screen.fill(COL["BLACK"])

        # ── World (terrain + objects) ─────────────────────────────────────
        self.world.render(self.screen, self.camera, _VIEWPORT)

        # ── Items & pawns (clipped to viewport) ───────────────────────────
        self.screen.set_clip(_VIEWPORT)

        for item in self.world.items:
            item.render(self.screen, self.camera, _VIEWPORT)

        for pawn in self.pawns:
            pawn.render(self.screen, self.camera, _VIEWPORT)

        # ── Drag-selection rectangle ──────────────────────────────────────
        self._draw_drag_rect()

        self.screen.set_clip(None)

        # ── HUD panels (drawn on top, no clipping) ────────────────────────
        self.hud.draw(self.screen, self)

        # ── Pause overlay ─────────────────────────────────────────────────
        if self.paused:
            self._draw_pause_overlay()

    def _draw_drag_rect(self) -> None:
        if self._drag_start is None:
            return

        mx, my = pygame.mouse.get_pos()

        # Clamp to viewport
        mx = max(_VIEWPORT.x, min(_VIEWPORT.right  - 1, mx))
        my = max(_VIEWPORT.y, min(_VIEWPORT.bottom - 1, my))

        sx, sy = self._drag_start
        x0, y0 = min(sx, mx), min(sy, my)
        x1, y1 = max(sx, mx), max(sy, my)
        rw, rh = x1 - x0 + 1, y1 - y0 + 1

        # Choose colour by current mode
        mode_colors = {
            MODE_CHOP:      COL["DES_CHOP"],
            MODE_MINE:      COL["DES_MINE"],
            MODE_STOCKPILE: COL["STOCKPILE"],
            MODE_CANCEL:    COL["RED"],
            MODE_SELECT:    COL["WHITE"],
        }
        col = mode_colors.get(self.mode, COL["WHITE"])

        # Semi-transparent fill
        if rw > 2 and rh > 2:
            ov = pygame.Surface((rw, rh), pygame.SRCALPHA)
            ov.fill((*col, 40))
            self.screen.blit(ov, (x0, y0))

        # Solid border
        pygame.draw.rect(self.screen, col, (x0, y0, rw, rh), 1)

    def _draw_pause_overlay(self) -> None:
        font = pygame.font.SysFont("georgia", 38, bold=True)
        text = font.render("⏸  PAUSED", True, COL["YELLOW"])
        # Drop-shadow
        shadow = font.render("⏸  PAUSED", True, COL["BLACK"])
        cx, cy = _VIEWPORT.centerx, _VIEWPORT.centery
        self.screen.blit(shadow, shadow.get_rect(center=(cx + 2, cy + 2)))
        self.screen.blit(text,   text.get_rect(center=(cx, cy)))
