"""Resolve branch packages without relying on a previous private workspace."""
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
sys.path[:0] = [str(PROJECT), str(PROJECT/'pr53/web'),
               str(PROJECT/'replay_model'), str(PROJECT.parent/'model')]
