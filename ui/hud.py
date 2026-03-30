# ─────────────────────────────────────────────────────────────────────────────
#  ui/hud.py
#  All on-screen UI: top bar, right panel, bottom toolbar.
#  The HUD owns no game state – it reads everything it needs from the Game
#  object passed to draw().
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations

import pygame
from typing import TYPE_CHECKING

from constants import (
    COL,
    FOOD,
    HUD_BOTTOM,
    HUD_RIGHT,
    HUD_TOP,
    MODE_CANCEL,
    MODE_CHOP,
    MODE_MINE,
    MODE_SELECT,
    MODE_STOCKPILE,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SEASONS,
    SPEEDS,
    STONE,
    WOOD,
    IDLE,
    MOVING,
    WORKING,
    SLEEPING,
    EATING,
)

if TYPE_CHECKING:
    from game import Game
    from entities.pawn import Pawn


# ─────────────────────────────────────────────────────────────────────────────
#  Internal helpers
# ─────────────────────────────────────────────────────────────────────────────

_STATE_LABELS: dict[str, str] = {
    IDLE    : "Idle",
    MOVING  : "Moving",
    WORKING : "Working",
    SLEEPING: "Sleeping",
    EATING  : "Eating",
}

_BTN_W   = 110
_BTN_H   = 46
_BTN_GAP = 8
_PAD     = 10


class _Button:
    """A single toolbar button."""

    def __init__(self, rect: pygame.Rect, label: str, shortcut: str, mode: str) -> None:
        self.rect     = rect
        self.label    = label
        self.shortcut = shortcut
        self.mode     = mode

    def draw(
        self,
        surf:    pygame.Surface,
        f_label: pygame.font.Font,
        f_key:   pygame.font.Font,
        active:  bool,
        hovered: bool,
    ) -> None:
        if active:
            bg = COL["UI_BTN_ACT"]
        elif hovered:
            bg = COL["UI_BTN_HOV"]
        else:
            bg = COL["UI_BTN"]

        pygame.draw.rect(surf, bg,              self.rect, border_radius=5)
        pygame.draw.rect(surf, COL["UI_BORDER"], self.rect, 1, border_radius=5)

        # Main label
        lbl = f_label.render(self.label, True, COL["UI_TEXT"])
        surf.blit(lbl, lbl.get_rect(center=(self.rect.centerx, self.rect.centery - 6)))

        # Keyboard shortcut hint
        key = f_key.render(self.shortcut, True, COL["UI_DIM"])
        surf.blit(key, key.get_rect(center=(self.rect.centerx, self.rect.centery + 9)))


# ─────────────────────────────────────────────────────────────────────────────
#  HUD
# ─────────────────────────────────────────────────────────────────────────────

class HUD:
    """
    Stateless renderer for all UI panels.

    Panels
    ------
    • Top bar   – title, game time / season, resource tallies, speed indicator
    • Right panel – colonist list when nothing selected; detailed pawn sheet
                    when a pawn is selected
    • Bottom toolbar – tool-mode buttons with keyboard shortcut hints
    """

    def __init__(self, screen_w: int = SCREEN_WIDTH, screen_h: int = SCREEN_HEIGHT) -> None:
        self.sw = screen_w
        self.sh = screen_h

        pygame.font.init()
        self.f_title = pygame.font.SysFont("georgia",   20, bold=True)
        self.f_lg    = pygame.font.SysFont("segoeui",   17, bold=True)
        self.f_med   = pygame.font.SysFont("segoeui",   14, bold=True)
        self.f_sm    = pygame.font.SysFont("segoeui",   12)
        self.f_xs    = pygame.font.SysFont("segoeui",   11)
        self.f_mono  = pygame.font.SysFont("monospace", 11)

        # Panel rects
        self.top_rect   = pygame.Rect(0, 0, screen_w, HUD_TOP)
        self.bot_rect   = pygame.Rect(0, screen_h - HUD_BOTTOM, screen_w, HUD_BOTTOM)
        self.right_rect = pygame.Rect(
            screen_w - HUD_RIGHT,
            HUD_TOP,
            HUD_RIGHT,
            screen_h - HUD_TOP - HUD_BOTTOM,
        )

        # Build toolbar buttons (centred in the bottom bar)
        _btn_defs = [
            (MODE_SELECT,    "Select",     "[S]"),
            (MODE_CHOP,      "Chop",       "[C]"),
            (MODE_MINE,      "Mine",       "[M]"),
            (MODE_STOCKPILE, "Stockpile",  "[Z]"),
            (MODE_CANCEL,    "Cancel",     "[X]"),
        ]
        total_w = len(_btn_defs) * _BTN_W + (len(_btn_defs) - 1) * _BTN_GAP
        bx      = (screen_w - total_w) // 2
        by      = screen_h - HUD_BOTTOM + (HUD_BOTTOM - _BTN_H) // 2
        self.buttons: list[_Button] = [
            _Button(
                pygame.Rect(bx + i * (_BTN_W + _BTN_GAP), by, _BTN_W, _BTN_H),
                lbl, shortcut, mode,
            )
            for i, (mode, lbl, shortcut) in enumerate(_btn_defs)
        ]

    # ══════════════════════════════════════════════════════════════════════════
    #  Public API
    # ══════════════════════════════════════════════════════════════════════════

    def draw(self, surf: pygame.Surface, game: "Game") -> None:
        """Draw the complete HUD onto *surf*."""
        mx, my = pygame.mouse.get_pos()
        self._draw_top    (surf, game)
        self._draw_bottom (surf, game, mx, my)
        self._draw_right  (surf, game)

    def hit_button(self, pos: tuple[int, int]) -> str | None:
        """Return the mode string if *pos* lands on a toolbar button, else None."""
        for btn in self.buttons:
            if btn.rect.collidepoint(pos):
                return btn.mode
        return None

    def in_hud(self, pos: tuple[int, int]) -> bool:
        """Return True if *pos* is over any HUD panel (not the game viewport)."""
        return (
            self.top_rect.collidepoint(pos)
            or self.bot_rect.collidepoint(pos)
            or self.right_rect.collidepoint(pos)
        )

    # ══════════════════════════════════════════════════════════════════════════
    #  Top bar
    # ══════════════════════════════════════════════════════════════════════════

    def _draw_top(self, surf: pygame.Surface, game: "Game") -> None:
        r = self.top_rect
        pygame.draw.rect(surf, COL["UI_BG"],     r)
        pygame.draw.rect(surf, COL["UI_BORDER"], r, 1)

        cy = r.centery

        # ── Left: game title ─────────────────────────────────────────────
        title = self.f_title.render("⚒  SLAV FORTRESS", True, COL["UI_TEXT"])
        surf.blit(title, (12, cy - title.get_height() // 2))

        # ── Centre: time & season ─────────────────────────────────────────
        total_mins = int(game.time)
        day        = total_mins // 1440 + 1
        mins_today = total_mins % 1440
        hour       = mins_today // 60
        minute     = mins_today % 60
        h12        = hour % 12 or 12
        ampm       = "AM" if hour < 12 else "PM"

        season_idx = ((day - 1) // 15) % 4
        season     = SEASONS[season_idx]

        time_str   = f"Day {day}   {h12}:{minute:02d} {ampm}   {season}"
        time_surf  = self.f_med.render(time_str, True, COL["UI_DIM"])
        surf.blit(time_surf, time_surf.get_rect(center=(self.sw // 2, cy)))

        # ── Right: resources + speed ──────────────────────────────────────
        wood_n  = game.world.count_items(WOOD,  in_stockpile_only=True)
        stone_n = game.world.count_items(STONE, in_stockpile_only=True)
        food_n  = game.world.count_items(FOOD,  in_stockpile_only=False)

        spd_str = (
            "⏸ PAUSED"
            if game.paused
            else f"▶ {SPEEDS[game.speed_idx]}×"
        )
        spd_col = COL["YELLOW"] if game.paused else COL["GREEN"]
        spd_s   = self.f_med.render(spd_str, True, spd_col)

        res_parts = [
            (f"Wood {wood_n}",  COL["ITEM_WOOD"]  if "ITEM_WOOD"  in COL else COL["ORANGE"]),
            (f"Stone {stone_n}", COL["ITEM_STONE"] if "ITEM_STONE" in COL else COL["UI_DIM"]),
            (f"Food {food_n}",   COL["ITEM_FOOD"]  if "ITEM_FOOD"  in COL else COL["RED"]),
        ]

        # Render right-to-left: speed → food → stone → wood
        rx = self.sw - HUD_RIGHT - 12
        surf.blit(spd_s, (rx - spd_s.get_width(), cy - spd_s.get_height() // 2))
        rx -= spd_s.get_width() + 20

        for label, col in reversed(res_parts):
            s = self.f_med.render(label, True, col)
            surf.blit(s, (rx - s.get_width(), cy - s.get_height() // 2))
            rx -= s.get_width() + 18

    # ══════════════════════════════════════════════════════════════════════════
    #  Bottom toolbar
    # ══════════════════════════════════════════════════════════════════════════

    def _draw_bottom(
        self,
        surf: pygame.Surface,
        game: "Game",
        mx: int,
        my: int,
    ) -> None:
        r = self.bot_rect
        pygame.draw.rect(surf, COL["UI_BG"],     r)
        pygame.draw.rect(surf, COL["UI_BORDER"], r, 1)

        # Speed hint (bottom-left)
        hint = self.f_xs.render(
            "WASD/Arrows: pan   Scroll: zoom   Space: pause   1-5: speed   Esc: deselect",
            True, COL["UI_DIM"],
        )
        surf.blit(hint, (12, r.y + 6))

        # Tool buttons
        for btn in self.buttons:
            btn.draw(
                surf,
                self.f_sm,
                self.f_xs,
                active  = (btn.mode == game.mode),
                hovered = btn.rect.collidepoint(mx, my),
            )

    # ══════════════════════════════════════════════════════════════════════════
    #  Right panel
    # ══════════════════════════════════════════════════════════════════════════

    def _draw_right(self, surf: pygame.Surface, game: "Game") -> None:
        r = self.right_rect
        pygame.draw.rect(surf, COL["UI_PANEL"], r)
        pygame.draw.rect(surf, COL["UI_BORDER"], r, 1)

        pawn = game.selected_pawn

        if pawn is None:
            self._draw_pawn_list(surf, game, r)
        else:
            self._draw_pawn_detail(surf, pawn, r)

    # ── Pawn list (no selection) ──────────────────────────────────────────────

    def _draw_pawn_list(
        self,
        surf: pygame.Surface,
        game: "Game",
        r:    pygame.Rect,
    ) -> None:
        x   = r.x + _PAD
        y   = r.y + _PAD

        hdr = self.f_med.render(f"COLONISTS  ({len(game.pawns)})", True, COL["UI_DIM"])
        surf.blit(hdr, (x, y))
        y += hdr.get_height() + 6

        pygame.draw.line(surf, COL["UI_BORDER"], (x, y), (r.right - _PAD, y))
        y += 6

        card_h = 58
        w      = r.width - _PAD * 2

        for pawn in game.pawns:
            if y + card_h > r.bottom - _PAD:
                break   # ran out of space

            card = pygame.Rect(x, y, w, card_h)
            pygame.draw.rect(surf, COL["UI_BG"],     card, border_radius=4)
            pygame.draw.rect(surf, COL["UI_BORDER"], card, 1, border_radius=4)

            # Name
            name_s = self.f_med.render(pawn.name, True, COL["UI_TEXT"])
            surf.blit(name_s, (x + 6, y + 5))

            # State
            state_label = _STATE_LABELS.get(pawn.state, pawn.state.capitalize())
            if pawn.job:
                state_label += f" · {pawn.job.kind}"
            st_s = self.f_xs.render(state_label, True, COL["UI_DIM"])
            surf.blit(st_s, (x + 6, y + 22))

            # Mini need bars (right half of card)
            bx  = x + w // 2
            bw  = w // 2 - 8
            bh  = 7
            self._bar(surf, bx, y +  8, bw, bh, pawn.health / 100, COL["BAR_HEALTH"])
            self._bar(surf, bx, y + 19, bw, bh, pawn.hunger / 100, COL["BAR_HUNGER"])
            self._bar(surf, bx, y + 30, bw, bh, pawn.energy / 100, COL["BAR_ENERGY"])
            self._bar(surf, bx, y + 41, bw, bh, pawn.mood   / 100, COL["BAR_MOOD"])

            # Tiny labels for bars
            for label, ly in (("H", y+8), ("F", y+19), ("E", y+30), ("M", y+41)):
                ls = self.f_xs.render(label, True, COL["UI_DIM"])
                surf.blit(ls, (bx - ls.get_width() - 3, ly))

            y += card_h + 6

        # Footer: job queue size
        footer = self.f_xs.render(
            f"Jobs queued: {len(game.js.queue)}   active: {len(game.js.active)}",
            True, COL["UI_DIM"],
        )
        surf.blit(footer, (x, r.bottom - footer.get_height() - 6))

    # ── Pawn detail (one pawn selected) ──────────────────────────────────────

    def _draw_pawn_detail(
        self,
        surf: pygame.Surface,
        pawn: "Pawn",
        r:    pygame.Rect,
    ) -> None:
        x   = r.x + _PAD
        y   = r.y + _PAD
        w   = r.width - _PAD * 2

        # ── Name & close hint ─────────────────────────────────────────────
        name_s = self.f_lg.render(pawn.name, True, COL["UI_TEXT"])
        surf.blit(name_s, (x, y))

        esc_s = self.f_xs.render("[Esc] deselect", True, COL["UI_DIM"])
        surf.blit(esc_s, (r.right - esc_s.get_width() - _PAD, y + 2))
        y += name_s.get_height() + 4

        # ── State / current job ───────────────────────────────────────────
        state_lbl = _STATE_LABELS.get(pawn.state, pawn.state.capitalize())
        job_lbl   = pawn.job.kind.upper() if pawn.job else "None"
        st_s      = self.f_xs.render(
            f"State: {state_lbl}   Job: {job_lbl}", True, COL["UI_DIM"]
        )
        surf.blit(st_s, (x, y))
        y += st_s.get_height() + 2

        # Work progress bar (only while working)
        if pawn.state == WORKING and pawn.job is not None and pawn.job.duration > 0:
            prog = min(1.0, pawn.w_timer / pawn.job.duration)
            self._bar(surf, x, y, w, 5, prog, COL["YELLOW"])
            y += 9

        y += 6
        self._divider(surf, x, y, w)
        y += 10

        # ── Need bars ─────────────────────────────────────────────────────
        need_rows = [
            ("Health", pawn.health, COL["BAR_HEALTH"]),
            ("Hunger", pawn.hunger, COL["BAR_HUNGER"]),
            ("Energy", pawn.energy, COL["BAR_ENERGY"]),
            ("Mood",   pawn.mood,   COL["BAR_MOOD"  ]),
        ]
        for label, val, col in need_rows:
            lbl_s = self.f_xs.render(f"{label}", True, COL["UI_DIM"])
            val_s = self.f_xs.render(f"{val:.0f}", True, COL["UI_TEXT"])
            surf.blit(lbl_s, (x, y))
            surf.blit(val_s, (r.right - _PAD - val_s.get_width(), y))
            y += lbl_s.get_height() + 1
            self._bar(surf, x, y, w, 10, val / 100, col)
            y += 14

        y += 4
        self._divider(surf, x, y, w)
        y += 10

        # ── Skills ────────────────────────────────────────────────────────
        skills_hdr = self.f_xs.render("SKILLS", True, COL["UI_DIM"])
        surf.blit(skills_hdr, (x, y))
        y += skills_hdr.get_height() + 4

        for sk_name, sk_val in pawn.skills.items():
            # Label
            lbl_s = self.f_xs.render(sk_name.capitalize(), True, COL["UI_TEXT"])
            surf.blit(lbl_s, (x + 4, y))
            # Bar (capped at 2× skill = full bar)
            self._bar(surf, x + 4, y + lbl_s.get_height() + 1,
                      w - 8, 7, min(1.0, sk_val / 2.0), COL["UI_BTN_ACT"])
            # Numeric
            num_s = self.f_xs.render(f"{sk_val:.2f}×", True, COL["UI_DIM"])
            surf.blit(num_s, (r.right - _PAD - num_s.get_width(), y))
            y += lbl_s.get_height() + 12

        y += 2
        self._divider(surf, x, y, w)
        y += 10

        # ── Position ──────────────────────────────────────────────────────
        pos_s = self.f_xs.render(
            f"Pos: ({pawn.tx}, {pawn.ty})   Path: {len(pawn.path)} steps",
            True, COL["UI_DIM"],
        )
        surf.blit(pos_s, (x, y))

    # ══════════════════════════════════════════════════════════════════════════
    #  Drawing primitives
    # ══════════════════════════════════════════════════════════════════════════

    @staticmethod
    def _bar(
        surf:  pygame.Surface,
        x: int, y: int,
        w: int, h: int,
        frac:  float,
        color: tuple[int, int, int],
    ) -> None:
        """Draw a filled progress bar with a dark background."""
        frac = max(0.0, min(1.0, frac))
        bg   = pygame.Rect(x, y, w, h)
        fg   = pygame.Rect(x, y, int(w * frac), h)

        pygame.draw.rect(surf, COL["BAR_BG"], bg, border_radius=2)
        if fg.width > 1:
            pygame.draw.rect(surf, color, fg, border_radius=2)

    @staticmethod
    def _divider(
        surf: pygame.Surface,
        x: int, y: int,
        w: int,
    ) -> None:
        """Draw a faint horizontal rule."""
        pygame.draw.line(surf, COL["UI_BORDER"], (x, y), (x + w, y))
