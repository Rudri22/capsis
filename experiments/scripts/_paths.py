"""Allow experiments to use the system without making the system depend on them."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
SYSTEM = ROOT / 'last-and-final-system'
sys.path[:0] = [str(SYSTEM), str(SYSTEM/'pr53/web'),
               str(SYSTEM/'replay_model'), str(ROOT/'model')]
