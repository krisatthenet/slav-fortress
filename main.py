# ─────────────────────────────────────────────────────────────────────────────
#  main.py  –  Entry point for Slav Fortress
# ─────────────────────────────────────────────────────────────────────────────
import sys
import os

# Ensure the project root is on the path so all local imports resolve correctly
# regardless of where Python is invoked from.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from game import Game


if __name__ == "__main__":
    Game().run()
