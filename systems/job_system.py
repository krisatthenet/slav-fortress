# ─────────────────────────────────────────────────────────────────────────────
#  systems/job_system.py
#  Job queue, priority-based assignment, and auto-generated survival jobs.
# ─────────────────────────────────────────────────────────────────────────────

from constants import (
    JOB_CHOP, JOB_MINE, JOB_HARVEST, JOB_HAUL, JOB_EAT, JOB_SLEEP,
    WORK_CHOP, WORK_MINE, WORK_HARVEST, WORK_EAT, WORK_HAUL,
    HUNGER_CRITICAL, SLEEP_THRESHOLD,
    FOOD,
)

# Priority table – lower number = higher urgency
_PRIORITY = {
    JOB_EAT    : 0,
    JOB_SLEEP  : 1,
    JOB_HAUL   : 2,
    JOB_HARVEST: 3,
    JOB_CHOP   : 4,
    JOB_MINE   : 5,
}

# How long each job type takes (game-seconds, before skill modifier)
_DURATION = {
    JOB_CHOP   : WORK_CHOP,
    JOB_MINE   : WORK_MINE,
    JOB_HARVEST: WORK_HARVEST,
    JOB_EAT    : WORK_EAT,
    JOB_HAUL   : WORK_HAUL,
    JOB_SLEEP  : 99_999,      # open-ended; pawn wakes itself via need check
}


class Job:
    """
    A single unit of work.

    Attributes
    ----------
    kind        : one of the JOB_* constants
    target      : (tx, ty) – the tile being acted upon
    work_pos    : (tx, ty) – where the pawn must stand to do the work
                  (often an adjacent passable tile; defaults to target)
    assigned_to : Pawn currently doing this job, or None
    done        : set True when finished or cancelled
    item        : Item reference for JOB_HAUL / JOB_EAT jobs
    timer       : accumulated work time (seconds); managed by the pawn
    """

    _ctr: int = 0

    def __init__(
        self,
        kind: str,
        target: tuple[int, int],
        work_pos: tuple[int, int] | None = None,
    ):
        self.id          = Job._ctr
        Job._ctr        += 1
        self.kind        = kind
        self.target      = target
        self.work_pos    = work_pos if work_pos is not None else target
        self.assigned_to = None
        self.done        = False
        self.item        = None   # Item ref for haul / eat
        self.timer       = 0.0   # work progress in game-seconds

    @property
    def priority(self) -> int:
        return _PRIORITY.get(self.kind, 99)

    @property
    def duration(self) -> float:
        return _DURATION.get(self.kind, 5.0)

    def __repr__(self) -> str:
        assigned = self.assigned_to.name if self.assigned_to else "—"
        return (
            f"Job(id={self.id}, kind={self.kind}, target={self.target}, "
            f"assigned={assigned}, done={self.done})"
        )


class JobSystem:
    """
    Central registry for all pending and active jobs.

    Design
    ------
    • *Posted* jobs (player-designated chop / mine / harvest) sit in
      ``queue`` until a pawn claims them.
    • *Auto-generated* survival jobs (eat, sleep, haul) are created
      on-the-fly inside ``get_job`` and go straight to ``active``.
    • Pawns call ``get_job`` each idle tick to receive their next task.
    • When a pawn can't reach a job it calls ``release``, which returns
      the job to ``queue`` so another pawn can attempt it.
    • When a pawn finishes a job it calls ``finish`` to clean up.
    """

    def __init__(self):
        self.queue : list[Job] = []   # unassigned player-posted jobs
        self.active: list[Job] = []   # jobs currently being worked

    # ══════════════════════════════════════════════════════════════════════════
    #  Queue management (called by Game / designate logic)
    # ══════════════════════════════════════════════════════════════════════════

    def post(self, job: Job) -> None:
        """Add a player-designated job to the queue."""
        self.queue.append(job)

    def cancel_at(self, tx: int, ty: int) -> None:
        """
        Remove every job whose *target* is (tx, ty) — both queued and active.
        Active jobs are flagged done so the assigned pawn will notice.
        """
        self.queue = [j for j in self.queue if j.target != (tx, ty)]
        for j in list(self.active):
            if j.target == (tx, ty):
                j.done = True           # pawn's _do_work will see this

    def release(self, job: Job) -> None:
        """
        Called when a pawn *cannot* complete a job (no path, out of range, etc.)
        Puts designated jobs back in the queue; discards one-off survival jobs.
        """
        if job in self.active:
            self.active.remove(job)

        if job.item:
            job.item.reserved_by = None
            job.item = None

        job.assigned_to = None
        job.done        = False
        job.timer       = 0.0

        # Only re-queue durable, player-posted job types
        if job.kind in (JOB_CHOP, JOB_MINE, JOB_HARVEST):
            self.queue.append(job)

    def finish(self, job: Job) -> None:
        """
        Called when a pawn successfully completes a job.
        Cleans up references; does NOT return the job to the queue.
        """
        job.done = True
        if job in self.active:
            self.active.remove(job)
        if job in self.queue:
            self.queue.remove(job)
        if job.item:
            job.item.reserved_by = None
            job.item             = None

    # ══════════════════════════════════════════════════════════════════════════
    #  Assignment  (called by Pawn every idle tick)
    # ══════════════════════════════════════════════════════════════════════════

    def get_job(self, pawn, world) -> Job | None:
        """
        Find the best available job for *pawn* and return it (already claimed).
        Returns None if no suitable job exists right now.

        Priority order
        --------------
        1. Emergency eat  (hunger < HUNGER_CRITICAL)
        2. Emergency sleep (energy < SLEEP_THRESHOLD)
        3. Opportunistic eat (hunger < 50)
        4. Haul loose items to stockpile
        5. Designated work (chop / mine / harvest), nearest first
        """

        # ── 1. Critical hunger ───────────────────────────────────────────────
        if pawn.hunger < HUNGER_CRITICAL:
            job = self._make_eat_job(pawn, world)
            if job:
                return job

        # ── 2. Critical energy ───────────────────────────────────────────────
        if pawn.energy < SLEEP_THRESHOLD:
            return self._make_sleep_job(pawn)

        # ── 3. Opportunistic eating ──────────────────────────────────────────
        if pawn.hunger < 50:
            job = self._make_eat_job(pawn, world)
            if job:
                return job

        # ── 4. Haul to stockpile ─────────────────────────────────────────────
        if world.has_stockpile():
            job = self._make_haul_job(pawn, world)
            if job:
                return job

        # ── 5. Player-designated work ────────────────────────────────────────
        best: Job | None = None
        best_dist        = float("inf")
        for job in self.queue:
            if job.assigned_to is not None:
                continue
            wp   = job.work_pos
            dist = abs(pawn.x - (wp[0] + 0.5)) + abs(pawn.y - (wp[1] + 0.5))
            if dist < best_dist:
                best_dist = dist
                best      = job

        if best:
            self._claim(best, pawn)
            return best

        return None

    # ══════════════════════════════════════════════════════════════════════════
    #  Auto-job factories
    # ══════════════════════════════════════════════════════════════════════════

    def _claim(self, job: Job, pawn) -> None:
        """Mark a queued job as taken and move it to active."""
        if job in self.queue:
            self.queue.remove(job)
        if job not in self.active:
            self.active.append(job)
        job.assigned_to = pawn

    def _make_eat_job(self, pawn, world) -> Job | None:
        """Find the nearest unreserved food item and create an eat job."""
        item = world.nearest_item(pawn.x, pawn.y, FOOD, exclude_reserved=True)
        if item is None:
            return None

        pos            = (int(item.x), int(item.y))
        job            = Job(JOB_EAT, pos, pos)
        job.item       = item
        item.reserved_by = pawn

        self._claim(job, pawn)
        return job

    def _make_sleep_job(self, pawn) -> Job:
        """Create an in-place sleep job at the pawn's current tile."""
        pos = (int(pawn.x), int(pawn.y))
        job = Job(JOB_SLEEP, pos, pos)
        self._claim(job, pawn)
        return job

    def _make_haul_job(self, pawn, world) -> Job | None:
        """
        Find the nearest loose (non-food, non-reserved, outside stockpile)
        item and create a haul job targeting a free stockpile cell.
        """
        item = world.nearest_unhauled_item(pawn.x, pawn.y)
        if item is None:
            return None

        dest = world.free_stockpile_spot(int(item.x), int(item.y))
        if dest is None:
            return None

        job            = Job(JOB_HAUL, dest, dest)
        job.item       = item
        item.reserved_by = pawn

        self._claim(job, pawn)
        return job

    # ══════════════════════════════════════════════════════════════════════════
    #  Debug helpers
    # ══════════════════════════════════════════════════════════════════════════

    def stats(self) -> str:
        return (
            f"JobSystem: queued={len(self.queue)}, active={len(self.active)}"
        )
