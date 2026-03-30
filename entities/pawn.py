# ─────────────────────────────────────────────────────────────────────────────
#  entities/pawn.py
#  Colonist entity: needs, AI state-machine, path-following, rendering.
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import pygame

from constants import (
    COL,
    EATING,
    ENERGY_CRITICAL,
    ENERGY_RATE,
    ENERGY_RESTORE,
    FOOD,
    HUNGER_CRITICAL,
    HUNGER_RATE,
    IDLE,
    JOB_CHOP,
    JOB_EAT,
    JOB_HAUL,
    JOB_HARVEST,
    JOB_MINE,
    JOB_SLEEP,
    MOVING,
    PAWN_SPEED,
    SLEEP_THRESHOLD,
    SLEEP_UNTIL,
    SLEEPING,
    STONE,
    WOOD,
    WORK_EAT,
    WORKING,
)
from world.tile import Designation, TileObj

if TYPE_CHECKING:
    from entities.item import Item
    from systems.job_system import Job, JobSystem
    from world.world import World

# ── Name / appearance pools ───────────────────────────────────────────────────
_NAMES = [
    "Bogdan", "Miroslav", "Vladislav", "Svetlana", "Tatiana",
    "Dmitri", "Ivan",     "Boris",     "Olga",     "Nadia",
    "Vasily", "Pyotr",    "Ludmila",   "Yaroslav", "Zoya",
]
_HAIR_COLORS = [
    (75,  48, 18),  # dark brown
    (50,  32, 12),  # very dark
    (28,  18,  8),  # near-black
    (175, 135, 72), # dirty blonde
    (215, 175, 95), # blonde
]
_CLOTH_COLORS = [
    (68,  88, 158),  # slate blue
    (88,  58, 138),  # muted purple
    (138, 78,  58),  # rust
    (58, 118,  78),  # forest green
    (118,  58,  58), # dark red
    (58,   78, 108), # steel
]


# ─────────────────────────────────────────────────────────────────────────────
#  Pawn
# ─────────────────────────────────────────────────────────────────────────────

class Pawn:
    """
    A single colonist.

    Update contract
    ---------------
    ``update(dt, real_dt, world, js)`` is called every frame.
    • *dt*      – game-speed-scaled seconds (used for needs, work timers)
    • *real_dt* – wall-clock seconds        (used for movement so pawns
                  don't visually teleport at high speed settings)

    State machine
    -------------
    IDLE     → ask JobSystem for work; wander if nothing available
    MOVING   → follow A* path towards job's work_pos
    WORKING  → accumulate work timer; apply job effect when done
    EATING   → wait WORK_EAT game-seconds then consume food item
    SLEEPING → restore energy; wake when energy ≥ SLEEP_UNTIL
    """

    _ctr: int = 0

    def __init__(self, x: int, y: int, name: str | None = None) -> None:
        self.id   = Pawn._ctr
        Pawn._ctr += 1

        # World position (float tile coords; 0.5 offset = centre of tile)
        self.x = float(x) + 0.5
        self.y = float(y) + 0.5

        self.name  = name or random.choice(_NAMES)
        self.hair  = random.choice(_HAIR_COLORS)
        self.cloth = random.choice(_CLOTH_COLORS)

        # ── Needs (0–100) ──────────────────────────────────────────────────
        self.health = 100.0
        self.hunger = random.uniform(55, 90)
        self.energy = random.uniform(55, 88)
        self.mood   = 72.0

        # ── Skills (work-speed multipliers) ───────────────────────────────
        self.skills: dict[str, float] = {
            "chopping": random.uniform(0.7, 1.6),
            "mining"  : random.uniform(0.7, 1.6),
            "hauling" : random.uniform(0.8, 1.5),
        }

        # ── Movement ──────────────────────────────────────────────────────
        self.path:  list[tuple[int, int]] = []
        self.speed: float                 = PAWN_SPEED   # tiles / real second

        # ── Job / state ───────────────────────────────────────────────────
        self.state:   str         = IDLE
        self.job:     "Job | None" = None
        self.w_timer: float       = 0.0   # accumulated work time (game-sec)
        self.i_timer: float       = 0.0   # idle poll timer

        # ── Animation ─────────────────────────────────────────────────────
        self.bob:    float = 0.0
        self.facing: int   = 1     # +1 = right, -1 = left

        # ── Selection ─────────────────────────────────────────────────────
        self.selected: bool = False

    # ── convenience ───────────────────────────────────────────────────────────

    @property
    def tx(self) -> int:
        return int(self.x)

    @property
    def ty(self) -> int:
        return int(self.y)

    # ══════════════════════════════════════════════════════════════════════════
    #  Main update
    # ══════════════════════════════════════════════════════════════════════════

    def update(
        self,
        dt:      float,
        real_dt: float,
        world:   "World",
        js:      "JobSystem",
    ) -> None:
        self._update_needs(dt)
        self._update_animation(real_dt)

        if   self.state == IDLE:     self._do_idle   (dt,      world, js)
        elif self.state == MOVING:   self._do_move   (real_dt, world, js)
        elif self.state == WORKING:  self._do_work   (dt,      world, js)
        elif self.state == EATING:   self._do_eat    (dt,      world, js)
        elif self.state == SLEEPING: self._do_sleep  (dt)

    # ══════════════════════════════════════════════════════════════════════════
    #  Needs
    # ══════════════════════════════════════════════════════════════════════════

    def _update_needs(self, dt: float) -> None:
        # Hunger depletes always
        self.hunger = max(0.0, self.hunger - HUNGER_RATE * dt)

        # Energy depletes while awake, restores while sleeping
        if self.state == SLEEPING:
            self.energy = min(100.0, self.energy + ENERGY_RESTORE * dt)
        else:
            self.energy = max(0.0, self.energy - ENERGY_RATE * dt)

        # Starvation damage
        if self.hunger <= 0:
            self.health = max(0.0, self.health - 0.08 * dt)

        # Mood drifts toward the average of hunger and energy
        avg_wellbeing = (self.hunger + self.energy) * 0.5
        self.mood += (avg_wellbeing - self.mood) * 0.004 * dt
        self.mood  = max(0.0, min(100.0, self.mood))

    # ══════════════════════════════════════════════════════════════════════════
    #  State handlers
    # ══════════════════════════════════════════════════════════════════════════

    # ── IDLE ──────────────────────────────────────────────────────────────────

    def _do_idle(self, dt: float, world: "World", js: "JobSystem") -> None:
        self.i_timer += dt

        # Don't spam the job system every frame – poll every ~0.4 game-seconds
        if self.i_timer < 0.4:
            return
        self.i_timer = 0.0

        # Ask the job system for work
        job = js.get_job(self, world)
        if job is not None:
            self._accept_job(job, world, js)
            return

        # Nothing to do → wander aimlessly
        if random.random() < 0.35:
            wx = self.tx + random.randint(-5, 5)
            wy = self.ty + random.randint(-5, 5)
            if world.passable(wx, wy):
                path = world.find_path((self.tx, self.ty), (wx, wy))
                if path:
                    self.path  = path
                    self.state = MOVING
                    # No job assigned – moving just to wander

    # ── MOVING ────────────────────────────────────────────────────────────────

    def _do_move(self, real_dt: float, world: "World", js: "JobSystem") -> None:
        if not self.path:
            self._on_path_end(world, js)
            return

        # Step toward the next waypoint
        nx, ny   = self.path[0][0] + 0.5, self.path[0][1] + 0.5
        dx, dy   = nx - self.x, ny - self.y
        dist     = math.hypot(dx, dy)
        step     = self.speed * real_dt

        if step >= dist or dist < 0.05:
            # Snap to waypoint and pop it
            self.x, self.y = nx, ny
            self.path.pop(0)
        else:
            inv = step / dist
            self.x += dx * inv
            self.y += dy * inv
            if abs(dx) > 0.05:
                self.facing = 1 if dx > 0 else -1

    def _on_path_end(self, world: "World", js: "JobSystem") -> None:
        """Called when the path list empties (we've arrived, or it was a wander)."""
        if self.job is None:
            # Was just wandering
            self.state = IDLE
            return

        job  = self.job
        dest = job.work_pos
        dist = math.hypot(self.x - (dest[0] + 0.5), self.y - (dest[1] + 0.5))

        if dist > 2.8:
            # Arrived at destination but we're still too far — give up
            js.release(job)
            self.job   = None
            self.state = IDLE
            return

        # Transition into the appropriate active state
        if job.kind == JOB_SLEEP:
            self.state   = SLEEPING
        elif job.kind == JOB_EAT:
            self.state   = EATING
            self.w_timer = 0.0
        else:
            self.state   = WORKING
            self.w_timer = 0.0

    # ── WORKING ───────────────────────────────────────────────────────────────

    def _do_work(self, dt: float, world: "World", js: "JobSystem") -> None:
        if self.job is None or self.job.done:
            self._abandon_job(js)
            return

        job = self.job

        # Check we haven't drifted too far from the target
        tp   = job.target
        dist = math.hypot(self.x - (tp[0] + 0.5), self.y - (tp[1] + 0.5))
        if dist > 3.2:
            js.release(job)
            self.job   = None
            self.state = IDLE
            return

        # Accumulate work time (skill speeds it up)
        skill = 1.0
        if job.kind == JOB_CHOP:    skill = self.skills["chopping"]
        elif job.kind == JOB_MINE:  skill = self.skills["mining"]
        elif job.kind == JOB_HAUL:  skill = self.skills["hauling"]

        self.w_timer += dt * skill
        if self.w_timer >= job.duration:
            self._complete_job(world, js)

    # ── EATING ────────────────────────────────────────────────────────────────

    def _do_eat(self, dt: float, world: "World", js: "JobSystem") -> None:
        if self.job is None or self.job.item is None:
            self.job   = None
            self.state = IDLE
            return

        self.w_timer += dt
        if self.w_timer >= WORK_EAT:
            item = self.job.item
            if item in world.items:
                world.items.remove(item)
                self.hunger = min(100.0, self.hunger + 48.0)
                self.mood   = min(100.0, self.mood   +  8.0)
            js.finish(self.job)
            self.job     = None
            self.w_timer = 0.0
            self.state   = IDLE

    # ── SLEEPING ──────────────────────────────────────────────────────────────

    def _do_sleep(self, dt: float) -> None:
        # Energy is updated in _update_needs; just check the wake condition here
        if self.energy >= SLEEP_UNTIL:
            if self.job is not None:
                self.job.done = True
                self.job      = None
            self.state = IDLE

    # ══════════════════════════════════════════════════════════════════════════
    #  Job helpers
    # ══════════════════════════════════════════════════════════════════════════

    def _accept_job(
        self,
        job:   "Job",
        world: "World",
        js:    "JobSystem",
    ) -> None:
        """Assign *job* to self and start pathfinding to its work_pos."""
        self.job = job

        if job.kind == JOB_SLEEP:
            # Sleep in place — no movement needed
            self.state   = SLEEPING
            self.w_timer = 0.0
            return

        path = world.find_path((self.tx, self.ty), job.work_pos)
        if path is None:
            # Unreachable — give job back
            js.release(job)
            self.job = None
            return

        self.path  = path
        self.state = MOVING

        # If we're already adjacent to the work position just go straight to work
        if not self.path:
            if job.kind == JOB_EAT:
                self.state   = EATING
                self.w_timer = 0.0
            else:
                self.state   = WORKING
                self.w_timer = 0.0

    def _abandon_job(self, js: "JobSystem") -> None:
        """Drop the current job without completing it."""
        if self.job is not None:
            js.release(self.job)
            self.job = None
        self.w_timer = 0.0
        self.state   = IDLE

    def _complete_job(self, world: "World", js: "JobSystem") -> None:
        """Apply the job's effect to the world, then clean up."""
        from entities.item import Item   # local import to avoid circular deps

        job    = self.job
        tx, ty = job.target
        tile   = world.get(tx, ty)

        # ── Chop tree → spawn wood logs ───────────────────────────────────
        if job.kind == JOB_CHOP:
            if tile and tile.has_tree:
                tile.remove_obj()
                for _ in range(random.randint(2, 4)):
                    world.items.append(
                        Item(WOOD,
                             tx + random.uniform(0.0, 0.9),
                             ty + random.uniform(0.0, 0.9))
                    )

        # ── Mine boulder → spawn stone chunks ─────────────────────────────
        elif job.kind == JOB_MINE:
            if tile and tile.has_boulder:
                tile.remove_obj()
                for _ in range(random.randint(2, 5)):
                    world.items.append(
                        Item(STONE,
                             tx + random.uniform(0.0, 0.9),
                             ty + random.uniform(0.0, 0.9))
                    )

        # ── Harvest bush → spawn food berries ─────────────────────────────
        elif job.kind == JOB_HARVEST:
            if tile and tile.has_bush:
                tile.designation = Designation.NONE
                # Bush stays — it will regrow (no regrow mechanic yet)
                for _ in range(random.randint(2, 4)):
                    world.items.append(
                        Item(FOOD,
                             tx + random.uniform(0.0, 0.9),
                             ty + random.uniform(0.0, 0.9))
                    )

        # ── Haul → teleport item to stockpile destination ─────────────────
        elif job.kind == JOB_HAUL:
            if job.item is not None and job.item in world.items:
                job.item.x = float(tx)
                job.item.y = float(ty)

        js.finish(job)
        self.job     = None
        self.w_timer = 0.0
        self.state   = IDLE

    # ══════════════════════════════════════════════════════════════════════════
    #  Animation
    # ══════════════════════════════════════════════════════════════════════════

    def _update_animation(self, real_dt: float) -> None:
        if self.state == MOVING:
            self.bob += real_dt * 9.0
        else:
            # Dampen bob so it fades when standing still
            self.bob *= (1.0 - min(1.0, real_dt * 12.0))

    # ══════════════════════════════════════════════════════════════════════════
    #  Rendering
    # ══════════════════════════════════════════════════════════════════════════

    def render(
        self,
        surf: pygame.Surface,
        cam,
        vp: pygame.Rect,
    ) -> None:
        sx, sy = cam.w2s(self.x, self.y)
        ts     = cam.tpx()
        r      = max(4, ts * 3 // 8)   # body radius

        # Cheap viewport cull
        if not (vp.x - r * 3 < sx < vp.right  + r * 3 and
                vp.y - r * 3 < sy < vp.bottom + r * 3):
            return

        bob_y = int(math.sin(self.bob) * max(1, r // 5))

        if self.state == SLEEPING:
            self._draw_sleeping(surf, sx, sy, r)
        else:
            self._draw_standing(surf, sx, sy + bob_y, r)

        # ── Overlays ──────────────────────────────────────────────────────
        if self.selected:
            pygame.draw.circle(
                surf, COL["PAWN_SEL"], (sx, sy + bob_y), r + 4, 2
            )

        # Hunger warning (red dot top-right)
        if self.hunger < HUNGER_CRITICAL:
            pygame.draw.circle(
                surf, COL["RED"], (sx + r, sy - r), max(2, ts // 7)
            )

        # Work-progress arc (yellow, clockwise from top)
        if self.state == WORKING and self.job is not None:
            dur  = self.job.duration
            prog = min(1.0, self.w_timer / dur) if dur > 0 else 0.0
            if prog > 0.01:
                arc_angle = math.pi * 2 * prog
                arc_rect  = pygame.Rect(sx - r, sy + bob_y - r, r * 2, r * 2)
                pygame.draw.arc(
                    surf, COL["YELLOW"], arc_rect,
                    math.pi / 2,
                    math.pi / 2 + arc_angle,
                    max(1, r // 4),
                )

        # Name tag (only when selected or at high zoom)
        if self.selected and ts >= 24:
            font  = pygame.font.SysFont("segoeui", max(9, ts // 3))
            label = font.render(self.name, True, COL["UI_TEXT"])
            surf.blit(label, (sx - label.get_width() // 2, sy - r - bob_y - label.get_height() - 2))

    # ── shape helpers ─────────────────────────────────────────────────────────

    def _draw_standing(
        self,
        surf: pygame.Surface,
        sx: int, sy: int,
        r: int,
    ) -> None:
        hr = max(3, r * 2 // 3)   # head radius

        # Torso
        tw = max(4, r * 3 // 4)
        th = max(4, r * 2 // 3)
        pygame.draw.rect(
            surf, self.cloth,
            (sx - tw // 2, sy + r // 3, tw, th),
        )

        # Head
        pygame.draw.circle(surf, COL["PAWN_SKIN"], (sx, sy - r // 4), hr)

        # Hair (arc across the top half)
        hair_rect = pygame.Rect(sx - hr, sy - r // 4 - hr, hr * 2, hr * 2)
        if hr >= 4:
            pygame.draw.arc(
                surf, self.hair,
                hair_rect,
                0.0, math.pi,
                max(2, hr // 2),
            )

        # Eye (single dot on the facing side)
        ex = sx + self.facing * max(1, hr // 3)
        ey = sy - r // 4
        pygame.draw.circle(surf, (30, 20, 10), (ex, ey), max(1, hr // 5))

        # Tiny feet / legs hint
        if r >= 8:
            leg_y = sy + r // 3 + th
            pygame.draw.line(
                surf, self.cloth,
                (sx - tw // 4, sy + r // 3 + th - 1),
                (sx - tw // 4, leg_y + max(2, r // 4)),
                max(1, tw // 4),
            )
            pygame.draw.line(
                surf, self.cloth,
                (sx + tw // 4, sy + r // 3 + th - 1),
                (sx + tw // 4, leg_y + max(2, r // 4)),
                max(1, tw // 4),
            )

    def _draw_sleeping(
        self,
        surf: pygame.Surface,
        sx: int, sy: int,
        r: int,
    ) -> None:
        # Horizontal ellipse to suggest a lying figure
        body_rect = pygame.Rect(sx - r, sy - r // 3, r * 2, r * 2 // 3)
        pygame.draw.ellipse(surf, COL["PAWN_SKIN"],  body_rect)
        # Cloth overlay
        cloth_rect = pygame.Rect(sx - r + r // 4, sy - r // 4,
                                 r * 3 // 2, r // 3)
        pygame.draw.ellipse(surf, self.cloth, cloth_rect)

        # "Zzz" text next to the figure
        if r >= 6:
            font = pygame.font.SysFont("monospace", max(8, r // 2), bold=True)
            zz   = font.render("zzz", True, (150, 150, 215))
            surf.blit(zz, (sx + r, sy - r // 2))

    # ══════════════════════════════════════════════════════════════════════════
    #  Debug
    # ══════════════════════════════════════════════════════════════════════════

    def __repr__(self) -> str:
        job_str = self.job.kind if self.job else "—"
        return (
            f"Pawn({self.name!r}, state={self.state}, job={job_str}, "
            f"hunger={self.hunger:.0f}, energy={self.energy:.0f})"
        )
