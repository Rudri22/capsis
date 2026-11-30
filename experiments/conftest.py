"""Test the optional experiments without changing the system's import paths."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SYSTEM = HERE.parent / 'last-and-final-system'
sys.path[:0] = [str(HERE/'scripts'), str(SYSTEM), str(SYSTEM/'pr53/web'),
               str(SYSTEM/'replay_model'), str(HERE.parent/'model')]

# Archived workspace helpers retain historical paths and are not active tests.
collect_ignore = ['archive']
