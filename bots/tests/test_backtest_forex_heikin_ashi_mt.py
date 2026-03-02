from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
ROOT = HERE.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backtest_forex_heikin_ashi_mt import build_non_overlapping_windows


def test_windows_no_overlap_ok() -> None:
    w = build_non_overlapping_windows(
        train_start_date="2025-01-01",
        train_end_date="2025-01-31",
        valid_start_date="2025-02-01",
        valid_end_date="2025-02-15",
        test_start_date="2025-02-16",
        test_end_date="2025-02-28",
    )
    assert w["train"]["end"] < w["validation"]["start"]
    assert w["validation"]["end"] < w["test"]["start"]


def test_windows_overlap_fails() -> None:
    with pytest.raises(ValueError):
        build_non_overlapping_windows(
            train_start_date="2025-01-01",
            train_end_date="2025-02-10",
            valid_start_date="2025-02-01",
            valid_end_date="2025-02-15",
            test_start_date="2025-02-16",
            test_end_date="2025-02-28",
        )

