# ─────────────────────────────────────────────────────────────────────────────
#  world/tile.py  –  Tile data: terrain type, placed object, designation flag
# ─────────────────────────────────────────────────────────────────────────────

from enum import Enum, auto


class Terrain(Enum):
    GRASS = auto()
    DIRT  = auto()
    WATER = auto()
    STONE = auto()
    SAND  = auto()


class TileObj(Enum):
    NONE    = auto()
    TREE    = auto()
    BOULDER = auto()
    BUSH    = auto()


class Designation(Enum):
    NONE    = auto()
    CHOP    = auto()
    MINE    = auto()
    HARVEST = auto()


class Tile:
    """
    Lightweight tile.  Uses __slots__ so a 100×100 world only allocates
    10 000 objects but stays memory-friendly.
    """
    __slots__ = ("terrain", "obj", "designation", "is_stockpile", "var")

    def __init__(
        self,
        terrain: Terrain = Terrain.GRASS,
        obj: TileObj     = TileObj.NONE,
        var: int         = 0,
    ):
        self.terrain      = terrain
        self.obj          = obj
        self.designation  = Designation.NONE
        self.is_stockpile = False
        self.var          = var          # small int used for visual variety

    # ── derived properties ────────────────────────────────────────────────────

    @property
    def passable(self) -> bool:
        """A tile is impassable if it is water or contains a blocking object."""
        if self.terrain == Terrain.WATER:
            return False
        if self.obj in (TileObj.TREE, TileObj.BOULDER):
            return False
        return True

    @property
    def has_tree(self) -> bool:
        return self.obj == TileObj.TREE

    @property
    def has_boulder(self) -> bool:
        return self.obj == TileObj.BOULDER

    @property
    def has_bush(self) -> bool:
        return self.obj == TileObj.BUSH

    # ── mutation helpers ──────────────────────────────────────────────────────

    def remove_obj(self) -> None:
        """Clear the placed object and any designation on this tile."""
        self.obj         = TileObj.NONE
        self.designation = Designation.NONE

    def __repr__(self) -> str:
        return (
            f"Tile(terrain={self.terrain.name}, obj={self.obj.name}, "
            f"des={self.designation.name}, stockpile={self.is_stockpile})"
        )
