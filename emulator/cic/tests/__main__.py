"""python -m cic.tests NAME --out DIR [--keep] [--mode M]: run one test in this process (what `cic test` starts for each test)."""
import argparse
import sys

from . import REGISTRY, load
from .harness import Test

ap = argparse.ArgumentParser()
ap.add_argument('name', choices=sorted(REGISTRY))
ap.add_argument('--out', required=True)
ap.add_argument('--keep', action='store_true')
ap.add_argument('--mode')
a = ap.parse_args()
sys.exit(load(a.name)(Test(a.name, a.out, a.keep, a.mode)))
