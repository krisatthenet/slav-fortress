# ─────────────────────────────────────────────────────────────────────────────
#  SLAV FORTRESS – constants.py
#  All magic numbers, tunable values and colours live here.
# ─────────────────────────────────────────────────────────────────────────────

# ── Window ────────────────────────────────────────────────────────────────────
SCREEN_WIDTH  = 1280
SCREEN_HEIGHT = 720
FPS           = 60
TITLE         = "Slav Fortress"

# ── World ─────────────────────────────────────────────────────────────────────
TILE_SIZE    = 32          # base pixels per tile (before zoom)
WORLD_WIDTH  = 100
WORLD_HEIGHT = 100

# ── UI layout (pixels) ────────────────────────────────────────────────────────
HUD_TOP    = 40
HUD_BOTTOM = 72
HUD_RIGHT  = 272

# ── Camera ────────────────────────────────────────────────────────────────────
CAM_SPEED   = 10           # tiles per second when panning
ZOOM_LEVELS = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
DEFAULT_ZOOM = 2           # index into ZOOM_LEVELS

# ── Game speed ────────────────────────────────────────────────────────────────
SPEEDS        = [0.5, 1.0, 2.0, 3.0, 5.0]
DEFAULT_SPEED = 1          # index into SPEEDS

# ── Pawn movement ─────────────────────────────────────────────────────────────
PAWN_SPEED = 4.0           # tiles per game-second

# ── Needs (rates are per game-second at 1× speed) ────────────────────────────
HUNGER_RATE    = 100 / 600    # empties in 10 game-minutes
ENERGY_RATE    = 100 / 1200   # empties in 20 game-minutes
ENERGY_RESTORE = 100 / 500    # fills while sleeping

HUNGER_CRITICAL  = 15         # triggers emergency eat job
ENERGY_CRITICAL  = 10         # triggers emergency sleep
SLEEP_THRESHOLD  = 20         # pawn seeks sleep below this
SLEEP_UNTIL      = 85         # pawn wakes above this

# ── Work durations (game-seconds, modified by skill) ─────────────────────────
WORK_CHOP    = 8.0
WORK_MINE    = 12.0
WORK_HARVEST = 5.0
WORK_EAT     = 3.0
WORK_HAUL    = 1.0

# ── Item types ────────────────────────────────────────────────────────────────
WOOD  = "wood"
STONE = "stone"
FOOD  = "food"

# ── Job types ─────────────────────────────────────────────────────────────────
JOB_CHOP    = "chop"
JOB_MINE    = "mine"
JOB_HARVEST = "harvest"
JOB_HAUL    = "haul"
JOB_EAT     = "eat"
JOB_SLEEP   = "sleep"

# ── Pawn states ───────────────────────────────────────────────────────────────
IDLE     = "idle"
MOVING   = "moving"
WORKING  = "working"
SLEEPING = "sleeping"
EATING   = "eating"

# ── Tool / cursor modes ───────────────────────────────────────────────────────
MODE_SELECT    = "select"
MODE_CHOP      = "chop"
MODE_MINE      = "mine"
MODE_STOCKPILE = "stockpile"
MODE_CANCEL    = "cancel"

# ── Seasons ───────────────────────────────────────────────────────────────────
SEASONS       = ["Spring", "Summer", "Autumn", "Winter"]
DAYS_PER_SEASON = 15

# ── Colours ───────────────────────────────────────────────────────────────────
COL = {
    # Terrain
    "GRASS"       : (76,  120,  43),
    "GRASS2"      : (86,  130,  50),
    "DIRT"        : (133,  94,  55),
    "WATER"       : (58,  130, 195),
    "WATER2"      : (42,  108, 172),
    "STONE"       : (105, 105, 115),
    "STONE2"      : (115, 115, 128),
    "SAND"        : (196, 176, 118),

    # World objects
    "TREE_TRUNK"  : (92,   64,  28),
    "TREE_TOP"    : (42,   98,  32),
    "TREE_TOP2"   : (34,   82,  26),
    "BOULDER"     : (118, 118, 128),
    "BOULDER_HI"  : (155, 155, 165),
    "BUSH"        : (148,  50,  90),
    "BERRY"       : (220,  60,  80),

    # Dropped items
    "ITEM_WOOD"   : (148,  94,  46),
    "ITEM_STONE"  : (145, 145, 155),
    "ITEM_FOOD"   : (210,  70,  70),

    # Pawns
    "PAWN_SKIN"   : (245, 195, 130),
    "PAWN_SEL"    : (255, 240,  80),

    # Designation overlays
    "DES_CHOP"    : (255, 180,  50),
    "DES_MINE"    : (180, 180, 255),
    "DES_HARVEST" : (255, 220,  80),
    "STOCKPILE"   : (200, 195,  80),

    # UI chrome
    "UI_BG"       : (22,   22,  32),
    "UI_PANEL"    : (32,   32,  48),
    "UI_BORDER"   : (65,   65,  95),
    "UI_TEXT"     : (218, 218, 228),
    "UI_DIM"      : (140, 140, 158),
    "UI_BTN"      : (45,   55,  85),
    "UI_BTN_HOV"  : (62,   74, 112),
    "UI_BTN_ACT"  : (75,  135, 195),

    # Need / stat bars
    "BAR_HEALTH"  : (55,  195,  55),
    "BAR_HUNGER"  : (195, 145,  55),
    "BAR_ENERGY"  : (55,  145, 195),
    "BAR_MOOD"    : (195,  95, 195),
    "BAR_BG"      : (40,   40,  55),

    # Generic
    "WHITE"       : (255, 255, 255),
    "BLACK"       : (0,     0,   0),
    "RED"         : (215,  55,  55),
    "YELLOW"      : (215, 215,  55),
    "GREEN"       : (55,  195,  55),
    "ORANGE"      : (215, 140,  40),
}
