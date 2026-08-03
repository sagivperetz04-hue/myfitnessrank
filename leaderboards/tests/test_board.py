"""Sort-key whitelisting, limit clamping, and public row shaping — no database required."""

import os

from cryptography.fernet import Fernet

# A throwaway key for the test process only; the real key comes from a Secret.
os.environ.setdefault("LEADERBOARD_ENC_KEY", Fernet.generate_key().decode())

from services.board import (  # noqa: E402 — env must be set before import
    MAX_LIMIT,
    SORT_COLUMNS,
    WORLD_RECORDS_KG,
    WR_MARGIN_KG,
    _row_to_public,
    clamp_limit,
    lift_cap,
    sort_column,
)
from services.crypto import encrypt_name  # noqa: E402


class TestSortColumn:
    def test_known_keys_map_to_columns(self):
        assert sort_column("total") == "total_kg"
        assert sort_column("ratio") == "bw_ratio"
        assert sort_column("bench") == "bench_kg"
        assert sort_column("deadlift") == "deadlift_kg"
        assert sort_column("squat") == "squat_kg"

    def test_unknown_key_falls_back_to_total(self):
        # An attacker-supplied sort can never reach SQL as-is.
        assert sort_column("bodyweight_kg; DROP TABLE") == "total_kg"
        assert sort_column("") == "total_kg"

    def test_every_column_is_a_real_table_column(self):
        for col in SORT_COLUMNS.values():
            assert col.replace("_", "").isalnum()


class TestClampLimit:
    def test_caps_at_max(self):
        assert clamp_limit(10_000) == MAX_LIMIT

    def test_floors_at_one(self):
        assert clamp_limit(0) == 1
        assert clamp_limit(-5) == 1

    def test_passes_through_valid(self):
        assert clamp_limit(50) == 50

    def test_invalid_defaults_to_max(self):
        assert clamp_limit("nope") == MAX_LIMIT


class TestLiftCap:
    def test_covers_the_three_competition_lifts(self):
        assert set(WORLD_RECORDS_KG) == {"squat_kg", "bench_kg", "deadlift_kg"}

    def test_cap_is_world_record_plus_margin(self):
        for field, record in WORLD_RECORDS_KG.items():
            assert lift_cap(field) == record + WR_MARGIN_KG

    def test_record_beating_submission_is_over_cap(self):
        # A squat past the world record + margin must fall outside the ceiling.
        assert 600 > lift_cap("squat_kg")

    def test_legitimate_elite_lift_is_within_cap(self):
        assert 500 <= lift_cap("squat_kg")
        assert clamp_limit(None) == MAX_LIMIT


class TestRowToPublic:
    def _row(self, **overrides):
        row = {
            "name_enc": encrypt_name("Ray Williams"),
            "bodyweight_kg": 180,
            "squat_kg": 490,
            "bench_kg": 340,
            "deadlift_kg": 420,
            "total_kg": 1250,
            "bw_ratio": 6.9444,
            "source": "user",
        }
        row.update(overrides)
        return row

    def test_complete_row_passes_through(self):
        entry = _row_to_public(1, self._row())
        assert entry["rank"] == 1
        assert entry["name"] == "Ray Williams"
        assert entry["squat_kg"] == 490.0
        assert entry["total_kg"] == 1250.0
        assert entry["bw_ratio"] == 6.9444

    def test_missing_lift_is_null_and_hides_total(self):
        # RND-025: 0 in a lift column means "not logged yet" — the lift shows
        # as null and the total/ratio stay hidden until all three are in.
        entry = _row_to_public(3, self._row(bench_kg=0, total_kg=910))
        assert entry["bench_kg"] is None
        assert entry["squat_kg"] == 490.0
        assert entry["deadlift_kg"] == 420.0
        assert entry["total_kg"] is None
        assert entry["bw_ratio"] is None
