from services.crypto import decrypt_name, encrypt_name

# Whitelist: maps the public `sort` query value to a real column. Lookups here
# are the ONLY way a column name reaches the SQL string, so sorting can never
# be an injection vector.
SORT_COLUMNS = {
    "total": "total_kg",
    "ratio": "bw_ratio",
    "bench": "bench_kg",
    "deadlift": "deadlift_kg",
    "squat": "squat_kg",
}
DEFAULT_SORT = "total"

VALID_SEXES = ("M", "F")
MAX_LIMIT = 200
# Ranking at or above this triggers the congratulations/verification mail
TOP_N = 200

# Per-lift ceilings (kg) this service enforces on every submission. The board is
# internet-reachable through the frontend proxy, so it cannot trust the backend
# to be the only caller — it validates independently. Must stay in sync with
# _WORLD_RECORDS_KG in backend/app.py and WORLD_RECORDS in frontend/src/App.jsx.
WORLD_RECORDS_KG = {
    "squat_kg": 525.0,
    "bench_kg": 355.0,
    "deadlift_kg": 505.0,
}
WR_MARGIN_KG = 2.0


def lift_cap(field: str) -> float:
    """Max accepted value (kg) for a per-lift field: world record + margin."""
    return WORLD_RECORDS_KG[field] + WR_MARGIN_KG


def sort_column(sort: str) -> str:
    """Resolve a public sort key to its column, falling back to total."""
    return SORT_COLUMNS.get(sort, SORT_COLUMNS[DEFAULT_SORT])


def clamp_limit(limit) -> int:
    try:
        n = int(limit)
    except (TypeError, ValueError):
        return MAX_LIMIT
    return max(1, min(n, MAX_LIMIT))


def _row_to_public(rank: int, row: dict) -> dict:
    # 0 in a lift column means "not logged yet" (RND-025) — surfaced as null so
    # the UI shows N/A. A total (and its BW ratio) only exists once all three
    # lifts are in; until then the stored partial sum stays private, it is only
    # used to rank the entry.
    lifts = {f: float(row[f]) or None for f in ("squat_kg", "bench_kg", "deadlift_kg")}
    complete = all(v is not None for v in lifts.values())
    return {
        "rank": rank,
        "name": decrypt_name(row["name_enc"]),
        "bodyweight_kg": float(row["bodyweight_kg"]),
        **lifts,
        "total_kg": float(row["total_kg"]) if complete else None,
        "bw_ratio": float(row["bw_ratio"]) if complete else None,
        "source": row["source"],
    }


def top_entries(conn, sex: str, sort: str, limit: int) -> list[dict]:
    col = sort_column(sort)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT name_enc, bodyweight_kg, squat_kg, bench_kg, deadlift_kg,
                   total_kg, bw_ratio, source
            FROM leaderboard_entries
            WHERE sex = %s
            ORDER BY {col} DESC, total_kg DESC, id ASC
            LIMIT %s
            """,
            (sex, clamp_limit(limit)),
        )
        rows = cur.fetchall()
    return [_row_to_public(i + 1, r) for i, r in enumerate(rows)]


def board_size(conn, sex: str) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS n FROM leaderboard_entries WHERE sex = %s", (sex,)
        )
        return cur.fetchone()["n"]


def submit_lift(
    conn,
    sex: str,
    user_id: int,
    username: str,
    squat_kg: float,
    bench_kg: float,
    deadlift_kg: float,
    bodyweight_kg: float,
) -> tuple[dict, dict]:
    """Upsert the user's row, keeping the best of each lift (overwrite-when-better).

    One row per (sex, user_id). total_kg is recomputed from the kept per-lift
    bests; bw_ratio is a generated column that follows total_kg automatically.

    Returns (public_entry, meta) — meta carries the row id and notified_at so
    the caller can decide whether the top-200 mail is still owed.
    """
    name_enc = encrypt_name(username)
    total_kg = squat_kg + bench_kg + deadlift_kg
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO leaderboard_entries
                (sex, source, user_id, name_enc, bodyweight_kg,
                 squat_kg, bench_kg, deadlift_kg, total_kg)
            VALUES (%s, 'user', %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (sex, user_id) WHERE source = 'user'
            DO UPDATE SET
                squat_kg      = GREATEST(leaderboard_entries.squat_kg, EXCLUDED.squat_kg),
                bench_kg      = GREATEST(leaderboard_entries.bench_kg, EXCLUDED.bench_kg),
                deadlift_kg   = GREATEST(leaderboard_entries.deadlift_kg, EXCLUDED.deadlift_kg),
                bodyweight_kg = EXCLUDED.bodyweight_kg,
                name_enc      = EXCLUDED.name_enc,
                total_kg      = GREATEST(leaderboard_entries.squat_kg, EXCLUDED.squat_kg)
                              + GREATEST(leaderboard_entries.bench_kg, EXCLUDED.bench_kg)
                              + GREATEST(leaderboard_entries.deadlift_kg, EXCLUDED.deadlift_kg),
                updated_at    = NOW()
            RETURNING id, notified_at, name_enc, bodyweight_kg, squat_kg, bench_kg,
                      deadlift_kg, total_kg, bw_ratio, source
            """,
            (
                sex,
                user_id,
                name_enc,
                bodyweight_kg,
                squat_kg,
                bench_kg,
                deadlift_kg,
                total_kg,
            ),
        )
        row = cur.fetchone()
        cur.execute(
            "SELECT COUNT(*) + 1 AS rank FROM leaderboard_entries "
            "WHERE sex = %s AND total_kg > %s",
            (sex, row["total_kg"]),
        )
        rank = cur.fetchone()["rank"]
    conn.commit()
    meta = {"id": row["id"], "notified_at": row["notified_at"]}
    return _row_to_public(rank, row), meta


def mark_notified(conn, entry_id: int) -> None:
    """Stamp an entry after its top-200 mail went out, so it is sent only once."""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE leaderboard_entries SET notified_at = NOW() WHERE id = %s",
            (entry_id,),
        )
    conn.commit()
