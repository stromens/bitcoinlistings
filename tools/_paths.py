"""Filesystem locations shared by the tools. Override with environment variables.

BLS_ROOT         repository root (default: the parent of tools/)
BLS_RESULTS_DIR  scratch/report output directory (default: <root>/results, git-ignored)
BLS_WORK_DIR     work directory for downloads and one-off builds (default: <root>/work, git-ignored)
"""
import os
from pathlib import Path

ROOT = Path(os.environ.get('BLS_ROOT') or Path(__file__).resolve().parent.parent)
RESULTS = Path(os.environ.get('BLS_RESULTS_DIR') or ROOT / 'results')
WORK = Path(os.environ.get('BLS_WORK_DIR') or ROOT / 'work')

ROOT_S = str(ROOT)
RESULTS_S = str(RESULTS)
WORK_S = str(WORK)
