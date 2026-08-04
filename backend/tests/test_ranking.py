"""Unit tests for ranking logic — no database required."""

from services.ranking import assign_tier, assign_weight_class, calculate_1rm


class TestCalculate1RM:
    def test_epley_formula(self):
        assert calculate_1rm(100, 5) == 116.7

    def test_single_rep_is_the_1rm_itself(self):
        assert calculate_1rm(100, 1) == 100

    def test_rounds_to_one_decimal(self):
        assert calculate_1rm(75, 8) == round(75 * (1 + 8 / 30), 1)

    def test_max_reps(self):
        assert calculate_1rm(60, 20) == round(60 * (1 + 20 / 30), 1)


class TestAssignWeightClass:
    def test_male_exact_class_boundary(self):
        assert assign_weight_class(59, "M") == 59

    def test_male_just_above_boundary(self):
        assert assign_weight_class(59.1, "M") == 66

    def test_male_mid_range(self):
        assert assign_weight_class(85, "M") == 93

    def test_male_heaviest_class(self):
        assert assign_weight_class(120, "M") == 120

    def test_male_open_class(self):
        assert assign_weight_class(121, "M") == 140

    def test_male_above_open_class(self):
        assert assign_weight_class(200, "M") == 140

    def test_female_exact_boundary(self):
        assert assign_weight_class(63, "F") == 63

    def test_female_open_class(self):
        assert assign_weight_class(85, "F") == 100


class TestAssignTier:
    def test_elite_at_99(self):
        assert assign_tier(99) == "Elite"

    def test_platinum_at_95(self):
        assert assign_tier(95) == "Platinum"

    def test_gold_at_90(self):
        assert assign_tier(90) == "Gold"

    def test_silver_at_75(self):
        assert assign_tier(75) == "Silver"

    def test_bronze_at_50(self):
        assert assign_tier(50) == "Bronze"

    def test_copper_at_0(self):
        assert assign_tier(0) == "Copper"

    def test_just_below_platinum(self):
        assert assign_tier(94) == "Gold"

    def test_just_below_gold(self):
        assert assign_tier(89) == "Silver"

    def test_just_below_silver(self):
        assert assign_tier(74) == "Bronze"

    def test_just_below_bronze(self):
        assert assign_tier(49) == "Copper"


class TestGlobalStandardsCalibration:
    """The seeded thresholds must stay inside what the submission gate allows.

    A threshold above the world record can never be met — /api/rank rejects
    anything over WR + 2 — so the tier behind it is unreachable. RND-028: the
    open-class deadlift capped at Platinum and a record total scored Gold.
    """

    @staticmethod
    def _load():
        import importlib.util
        import pathlib
        import re

        base = pathlib.Path(__file__).resolve().parent.parent
        spec = importlib.util.spec_from_file_location(
            "gen", base / "scripts" / "generate_global_standards.py"
        )
        gen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gen)

        sql = (base / "scripts" / "seed_global_standards.sql").read_text()
        rows = [
            (m[1], m[2], int(m[3]), int(m[4]), float(m[5]), m[6])
            for m in re.finditer(
                r"\('(\w+)', '(\w)', (\d+), (\d+), ([\d.]+), '(\w+)'\)", sql
            )
        ]
        assert rows, "seed SQL parsed empty"
        return gen.WORLD_RECORDS_KG, rows

    def test_no_threshold_exceeds_its_world_record(self):
        records, rows = self._load()
        over = [r for r in rows if r[4] > records[r[0]]]
        assert over == [], f"thresholds above the world record: {over}"

    def test_top_tier_is_reachable_for_every_lift_and_class(self):
        records, rows = self._load()
        margin = 2
        unreachable = []
        for lift, sex, wc, pct, min_kg, track in rows:
            if track != "competition" or pct != 99:
                continue
            if min_kg > records[lift] + margin:
                unreachable.append((lift, sex, wc, min_kg))
        assert unreachable == [], f"Elite unreachable for: {unreachable}"

    def test_seed_upserts_so_a_persisted_db_can_be_corrected(self):
        # initdb only runs on a fresh volume; DO NOTHING would leave stale
        # thresholds in place forever on staging and prod.
        import pathlib

        sql = (
            pathlib.Path(__file__).resolve().parent.parent
            / "scripts"
            / "seed_global_standards.sql"
        ).read_text()
        assert "DO UPDATE SET min_kg = EXCLUDED.min_kg" in sql
        assert "ON CONFLICT DO NOTHING" not in sql
