import hashlib
import secrets
import os
import math
import sqlite3
from datetime import datetime, timezone
import time
import uuid
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "reaction_rush.db"

TOTAL_ROUNDS = 5
MIN_REACTION_MS = 100
MAX_REACTION_MS = 5000
RUN_TTL_SECONDS = 15 * 60
DAILY_CHALLENGE_VERSION = 1
CHALLENGE_CODE_LENGTH = 8
CHALLENGE_EXPIRY_DAYS = 30

app = FastAPI(title="Reaction Rush API", version="1.0.0")
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "RR_ALLOWED_ORIGINS",
        "http://localhost:5500,http://127.0.0.1:5500"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

class StartRun(BaseModel):
    player_id: str = Field(min_length=20, max_length=64)
    username: str = Field(min_length=1, max_length=20)
    mode: str = Field(default="global", pattern="^(global|daily|challenge)$")
    challenge_code: str | None = Field(default=None, min_length=8, max_length=8)

class SubmitRun(BaseModel):
    player_id: str = Field(min_length=20, max_length=64)
    username: str = Field(min_length=1, max_length=20)
    run_id: str = Field(min_length=36, max_length=36)
    results_ms: list[float] = Field(min_length=5, max_length=5)
    challenge_code: str | None = Field(default=None, min_length=8, max_length=8)

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with closing(db()) as conn:
        # --- players ---
        conn.execute("""
            CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
        """)

        # --- runs ---
        conn.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                player_id TEXT NOT NULL,
                started_at INTEGER NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0,
                mode TEXT NOT NULL DEFAULT 'global',
                challenge_date TEXT,
                challenge_code TEXT,
                FOREIGN KEY(player_id) REFERENCES players(player_id)
            )
        """)

        # --- scores ---
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_id TEXT,
                username TEXT NOT NULL,
                average_ms REAL NOT NULL,
                fastest_ms REAL NOT NULL,
                rounds INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)
        score_cols = {r["name"] for r in conn.execute("PRAGMA table_info(scores)")}
        if "player_id" not in score_cols:
            conn.execute("ALTER TABLE scores ADD COLUMN player_id TEXT")

        # --- player_best ---
        # v0.2.x had a different player_best schema:
        #   username TEXT PRIMARY KEY, ...
        # v0.3 needs:
        #   player_id TEXT PRIMARY KEY, username TEXT, ...
        # Detect and migrate the old table instead of trying to INSERT into
        # a column that does not exist.
        best_cols = {r["name"] for r in conn.execute("PRAGMA table_info(player_best)")}
        if best_cols and "player_id" not in best_cols:
            conn.execute("ALTER TABLE player_best RENAME TO player_best_legacy")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_best (
                player_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                average_ms REAL NOT NULL,
                fastest_ms REAL NOT NULL,
                rounds INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_scores (
                challenge_date TEXT NOT NULL,
                player_id TEXT NOT NULL,
                username TEXT NOT NULL,
                average_ms REAL NOT NULL,
                fastest_ms REAL NOT NULL,
                rounds INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                PRIMARY KEY (challenge_date, player_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS challenges (
                challenge_code TEXT PRIMARY KEY,
                challenger_id TEXT NOT NULL,
                challenger_username TEXT NOT NULL,
                challenger_average_ms REAL NOT NULL,
                challenger_fastest_ms REAL NOT NULL,
                created_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                FOREIGN KEY(challenger_id) REFERENCES players(player_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS challenge_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                challenge_code TEXT NOT NULL,
                player_id TEXT NOT NULL,
                username TEXT NOT NULL,
                average_ms REAL NOT NULL,
                fastest_ms REAL NOT NULL,
                won INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)

        now = int(time.time())

        # Migrate legacy best rows first.
        legacy_exists = conn.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='player_best_legacy'
        """).fetchone()

        if legacy_exists:
            legacy_rows = conn.execute("""
                SELECT username, average_ms, fastest_ms, rounds, created_at
                FROM player_best_legacy
            """).fetchall()

            for row in legacy_rows:
                pid = "legacy-" + hashlib.sha256(
                    row["username"].encode("utf-8")
                ).hexdigest()[:32]

                conn.execute("""
                    INSERT OR IGNORE INTO players(
                        player_id, username, created_at, updated_at
                    ) VALUES (?, ?, ?, ?)
                """, (
                    pid, row["username"],
                    row["created_at"], now
                ))

                conn.execute("""
                    INSERT OR IGNORE INTO player_best(
                        player_id, username, average_ms, fastest_ms,
                        rounds, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    pid, row["username"], row["average_ms"],
                    row["fastest_ms"], row["rounds"], row["created_at"]
                ))

            conn.execute("DROP TABLE player_best_legacy")

        # Give old v0.2.x score rows a stable legacy player identity.
        legacy_scores = conn.execute("""
            SELECT username,
                   MIN(average_ms) AS average_ms,
                   MIN(fastest_ms) AS fastest_ms,
                   MIN(rounds) AS rounds,
                   MIN(created_at) AS created_at
            FROM scores
            WHERE player_id IS NULL OR player_id = ''
            GROUP BY username
        """).fetchall()

        for row in legacy_scores:
            pid = "legacy-" + hashlib.sha256(
                row["username"].encode("utf-8")
            ).hexdigest()[:32]

            conn.execute("""
                INSERT OR IGNORE INTO players(
                    player_id, username, created_at, updated_at
                ) VALUES (?, ?, ?, ?)
            """, (
                pid, row["username"], row["created_at"], now
            ))

            conn.execute("""
                UPDATE scores
                SET player_id = ?
                WHERE username = ?
                  AND (player_id IS NULL OR player_id = '')
            """, (pid, row["username"]))

            # If this player has no migrated best yet, seed it from history.
            conn.execute("""
                INSERT OR IGNORE INTO player_best(
                    player_id, username, average_ms, fastest_ms,
                    rounds, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                pid, row["username"], row["average_ms"],
                row["fastest_ms"], row["rounds"], row["created_at"]
            ))

        run_cols = {r["name"] for r in conn.execute("PRAGMA table_info(runs)")}
        if "mode" not in run_cols:
            conn.execute("ALTER TABLE runs ADD COLUMN mode TEXT NOT NULL DEFAULT 'global'")
        if "challenge_date" not in run_cols:
            conn.execute("ALTER TABLE runs ADD COLUMN challenge_date TEXT")
        if "challenge_code" not in run_cols:
            conn.execute("ALTER TABLE runs ADD COLUMN challenge_code TEXT")

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_scores_player ON scores(player_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_best_average ON player_best(average_ms)"
        )
        conn.commit()

@app.on_event("startup")
def startup():
    init_db()


def utc_date():
    return datetime.now(timezone.utc).date().isoformat()

def daily_delays(challenge_date: str):
    # Public, deterministic daily challenge sequence. This makes every player
    # face the same five wait timings while the server still owns the run.
    digest = hashlib.sha256(
        f"reaction-rush:{DAILY_CHALLENGE_VERSION}:{challenge_date}".encode("utf-8")
    ).digest()
    delays = []
    for i in range(TOTAL_ROUNDS):
        n = int.from_bytes(digest[i * 4:(i + 1) * 4], "big")
        delays.append(1400 + (n % 2601))
    return delays

def make_challenge_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(CHALLENGE_CODE_LENGTH))
        with closing(db()) as conn:
            if not conn.execute("SELECT 1 FROM challenges WHERE challenge_code = ?", (code,)).fetchone():
                return code

@app.get("/health")
def health():
    return {"status": "ok", "service": "reaction-rush", "version": app.version}

@app.post("/runs/start")
def start_run(payload: StartRun):
    username = " ".join(payload.username.strip().split())
    if not username:
        raise HTTPException(400, "Username is required")

    mode = payload.mode
    challenge_date = utc_date() if mode == "daily" else None
    challenge_code = payload.challenge_code.upper().strip() if payload.challenge_code else None
    now = int(time.time())

    if mode == "challenge":
        if not challenge_code:
            raise HTTPException(400, "Challenge code is required")
        with closing(db()) as conn:
            challenge = conn.execute("""
                SELECT challenger_id, expires_at
                FROM challenges WHERE challenge_code = ?
            """, (challenge_code,)).fetchone()
            if not challenge:
                raise HTTPException(404, "Challenge not found")
            if challenge["expires_at"] < now:
                raise HTTPException(410, "Challenge expired")
            if challenge["challenger_id"] == payload.player_id:
                raise HTTPException(400, "You cannot accept your own challenge")

    with closing(db()) as conn:
        conn.execute("""
            INSERT INTO players(player_id, username, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(player_id) DO UPDATE SET
                username = excluded.username,
                updated_at = excluded.updated_at
        """, (payload.player_id, username, now, now))

        run_id = str(uuid.uuid4())
        conn.execute("""
            INSERT INTO runs(
                run_id, player_id, started_at, completed, mode,
                challenge_date, challenge_code
            )
            VALUES (?, ?, ?, 0, ?, ?, ?)
        """, (
            run_id, payload.player_id, now, mode,
            challenge_date, challenge_code
        ))
        conn.commit()

    response = {
        "run_id": run_id,
        "mode": mode,
        "rounds": TOTAL_ROUNDS,
        "min_reaction_ms": MIN_REACTION_MS,
        "max_reaction_ms": MAX_REACTION_MS,
        "expires_in_seconds": RUN_TTL_SECONDS,
    }
    if mode == "daily":
        response["challenge_date"] = challenge_date
        response["challenge_version"] = DAILY_CHALLENGE_VERSION
        response["delays_ms"] = daily_delays(challenge_date)
    elif mode == "challenge":
        response["challenge_code"] = challenge_code
    return response


@app.post("/runs/submit")
def submit_run(payload: SubmitRun):
    username = " ".join(payload.username.strip().split())
    if not username:
        raise HTTPException(400, "Username is required")
    # Reject NaN / Infinity before any database mutation.
    values = payload.results_ms
    if len(values) != TOTAL_ROUNDS:
        raise HTTPException(400, "Exactly five round results are required")
    if any(not math.isfinite(float(v)) for v in values):
        raise HTTPException(400, "Reaction time must be a finite number")
    if any(v < MIN_REACTION_MS or v > MAX_REACTION_MS for v in values):
        raise HTTPException(400, "Reaction time outside allowed range")
    average = sum(values) / TOTAL_ROUNDS
    fastest = min(values)
    with closing(db()) as conn:
        run = conn.execute("""
            SELECT run_id, player_id, started_at, completed, mode,
                   challenge_date, challenge_code
            FROM runs
            WHERE run_id = ?
        """, (payload.run_id,)).fetchone()
        if not run:
            raise HTTPException(404, "Run not found")
        if run["player_id"] != payload.player_id:
            raise HTTPException(403, "Run does not belong to this player")
        if run["completed"]:
            raise HTTPException(409, "Run already submitted")
        age = int(time.time()) - run["started_at"]
        if age < 0 or age > RUN_TTL_SECONDS:
            raise HTTPException(400, "Run expired")
        # ----------------------------------------------------
        # Challenge validation happens BEFORE claiming the run.
        # This prevents a failed challenge submission from
        # consuming the run.
        # ----------------------------------------------------
        challenge_result = None
        challenge = None
        if run["mode"] == "challenge":
            code = run["challenge_code"]
            if not code:
                raise HTTPException(400, "Challenge code is required")
            challenge = conn.execute("""
                SELECT challenge_code, challenger_id, challenger_username,
                       challenger_average_ms, challenger_fastest_ms, expires_at
                FROM challenges
                WHERE challenge_code = ?
            """, (code,)).fetchone()
            if not challenge:
                raise HTTPException(404, "Challenge not found")
            if challenge["expires_at"] < int(time.time()):
                raise HTTPException(410, "Challenge expired")
            if challenge["challenger_id"] == payload.player_id:
                raise HTTPException(400, "You cannot accept your own challenge")
        # ----------------------------------------------------
        # ATOMIC RUN CLAIM
        #
        # Only one request can transition completed:
        # 0 -> 1.
        #
        # If another request already claimed/submitted it,
        # rowcount will be 0 and this request is rejected.
        # ----------------------------------------------------
        claim_cursor = conn.execute("""
            UPDATE runs
            SET completed = 1
            WHERE run_id = ?
              AND player_id = ?
              AND completed = 0
        """, (payload.run_id, payload.player_id))
        if claim_cursor.rowcount != 1:
            raise HTTPException(409, "Run already submitted")
        # ----------------------------------------------------
        # Save score attempt.
        # ----------------------------------------------------
        conn.execute("""
            INSERT INTO scores(
                player_id, username, average_ms, fastest_ms,
                rounds, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            payload.player_id,
            username,
            average,
            fastest,
            TOTAL_ROUNDS,
            int(time.time())
        ))
        # ----------------------------------------------------
        # Daily best
        # ----------------------------------------------------
        if run["mode"] == "daily":
            challenge_date = run["challenge_date"]
            old_daily = conn.execute("""
                SELECT average_ms
                FROM daily_scores
                WHERE challenge_date = ?
                  AND player_id = ?
            """, (
                challenge_date,
                payload.player_id
            )).fetchone()
            if old_daily is None:
                conn.execute("""
                    INSERT INTO daily_scores(
                        challenge_date, player_id, username,
                        average_ms, fastest_ms, rounds, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    challenge_date,
                    payload.player_id,
                    username,
                    average,
                    fastest,
                    TOTAL_ROUNDS,
                    int(time.time())
                ))
            else:
                # Keep display name current.
                conn.execute("""
                    UPDATE daily_scores
                    SET username = ?
                    WHERE challenge_date = ?
                      AND player_id = ?
                """, (
                    username,
                    challenge_date,
                    payload.player_id
                ))
                if average < old_daily["average_ms"]:
                    conn.execute("""
                        UPDATE daily_scores
                        SET average_ms = ?,
                            fastest_ms = ?,
                            rounds = ?,
                            created_at = ?
                        WHERE challenge_date = ?
                          AND player_id = ?
                    """, (
                        average,
                        fastest,
                        TOTAL_ROUNDS,
                        int(time.time()),
                        challenge_date,
                        payload.player_id
                    ))
        # ----------------------------------------------------
        # Global personal best
        # ----------------------------------------------------
        old = conn.execute("""
            SELECT average_ms
            FROM player_best
            WHERE player_id = ?
        """, (payload.player_id,)).fetchone()
        is_new_best = old is None or average < old["average_ms"]
        if old is None:
            conn.execute("""
                INSERT INTO player_best(
                    player_id, username, average_ms,
                    fastest_ms, rounds, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                payload.player_id,
                username,
                average,
                fastest,
                TOTAL_ROUNDS,
                int(time.time())
            ))
        else:
            # Username belongs to the player identity.
            conn.execute("""
                UPDATE player_best
                SET username = ?
                WHERE player_id = ?
            """, (
                username,
                payload.player_id
            ))
            if is_new_best:
                conn.execute("""
                    UPDATE player_best
                    SET average_ms = ?,
                        fastest_ms = ?,
                        rounds = ?,
                        created_at = ?
                    WHERE player_id = ?
                """, (
                    average,
                    fastest,
                    TOTAL_ROUNDS,
                    int(time.time()),
                    payload.player_id
                ))
        # ----------------------------------------------------
        # Challenge attempt
        # ----------------------------------------------------
        if run["mode"] == "challenge":
            code = run["challenge_code"]
            won = average < challenge["challenger_average_ms"]
            tied = average == challenge["challenger_average_ms"]
            conn.execute("""
                INSERT INTO challenge_attempts(
                    challenge_code, player_id, username,
                    average_ms, fastest_ms, won, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                code,
                payload.player_id,
                username,
                average,
                fastest,
                int(won),
                int(time.time())
            ))
            challenge_result = {
                "code": code,
                "challenger_username": challenge["challenger_username"],
                "challenger_average_ms": round(
                    challenge["challenger_average_ms"]
                ),
                "challenger_fastest_ms": round(
                    challenge["challenger_fastest_ms"]
                ),
                "your_average_ms": round(average),
                "your_fastest_ms": round(fastest),
                "won": won,
                "tied": tied,
                "margin_ms": round(
                    abs(average - challenge["challenger_average_ms"])
                ),
            }
        # ----------------------------------------------------
        # Commit AFTER every database operation succeeds.
        # ----------------------------------------------------
        conn.commit()
        # ----------------------------------------------------
        # Ranking
        # ----------------------------------------------------
        if run["mode"] == "daily":
            # Rank of THIS submitted attempt among today's best scores.
            run_rank_row = conn.execute("""
                SELECT COUNT(*) + 1 AS rank
                FROM daily_scores
                WHERE challenge_date = ?
                  AND average_ms < ?
            """, (
                run["challenge_date"],
                average
            )).fetchone()
            # Rank of player's saved daily best.
            best_rank_row = conn.execute("""
                SELECT COUNT(*) + 1 AS rank
                FROM daily_scores
                WHERE challenge_date = ?
                  AND average_ms < (
                      SELECT average_ms
                      FROM daily_scores
                      WHERE challenge_date = ?
                        AND player_id = ?
                  )
            """, (
                run["challenge_date"],
                run["challenge_date"],
                payload.player_id
            )).fetchone()
            total_row = conn.execute("""
                SELECT COUNT(*) AS total
                FROM daily_scores
                WHERE challenge_date = ?
            """, (
                run["challenge_date"],
            )).fetchone()
        else:
            # Rank of THIS submitted attempt compared with
            # all saved personal bests.
            run_rank_row = conn.execute("""
                SELECT COUNT(*) + 1 AS rank
                FROM player_best
                WHERE average_ms < ?
            """, (average,)).fetchone()
            # Rank of player's saved personal best.
            best_rank_row = conn.execute("""
                SELECT COUNT(*) + 1 AS rank
                FROM player_best
                WHERE average_ms < (
                    SELECT average_ms
                    FROM player_best
                    WHERE player_id = ?
                )
            """, (
                payload.player_id,
            )).fetchone()
            total_row = conn.execute("""
                SELECT COUNT(*) AS total
                FROM player_best
            """).fetchone()
    return {
        "accepted": True,
        "mode": run["mode"],
        "challenge_date": run["challenge_date"],
        "new_personal_best": is_new_best,
        "average_ms": round(average),
        "fastest_ms": round(fastest),
        "run_rank": run_rank_row["rank"],
        "best_rank": best_rank_row["rank"],
        "rank": best_rank_row["rank"],
        "total_players": total_row["total"],
        "challenge_result": challenge_result,
    }
@app.post("/challenges")
def create_challenge(player_id: str):
    now = int(time.time())
    expires = now + CHALLENGE_EXPIRY_DAYS * 86400
    with closing(db()) as conn:
        player = conn.execute("""
            SELECT player_id, username, average_ms, fastest_ms
            FROM player_best WHERE player_id = ?
        """, (player_id,)).fetchone()
        if not player:
            raise HTTPException(400, "Play a full game before creating a challenge")
        code = make_challenge_code()
        conn.execute("""
            INSERT INTO challenges(
                challenge_code, challenger_id, challenger_username,
                challenger_average_ms, challenger_fastest_ms, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (code, player["player_id"], player["username"], player["average_ms"],
              player["fastest_ms"], now, expires))
        conn.commit()
    return {
        "code": code,
        "challenger_username": player["username"],
        "average_ms": round(player["average_ms"]),
        "fastest_ms": round(player["fastest_ms"]),
        "expires_at": expires,
    }

@app.get("/challenges/{code}")
def get_challenge(code: str):
    code = code.upper().strip()
    with closing(db()) as conn:
        challenge = conn.execute("""
            SELECT challenge_code, challenger_id, challenger_username,
                   challenger_average_ms, challenger_fastest_ms,
                   created_at, expires_at
            FROM challenges WHERE challenge_code = ?
        """, (code,)).fetchone()
        if not challenge:
            raise HTTPException(404, "Challenge not found")
        if challenge["expires_at"] < int(time.time()):
            raise HTTPException(410, "Challenge expired")
        attempts = conn.execute("""
            SELECT username, average_ms, fastest_ms, won, created_at
            FROM challenge_attempts
            WHERE challenge_code = ?
            ORDER BY average_ms ASC, created_at ASC
        """, (code,)).fetchall()
    return {
        "code": challenge["challenge_code"],
        "challenger": {
            "player_id": challenge["challenger_id"],
            "username": challenge["challenger_username"],
            "average_ms": round(challenge["challenger_average_ms"]),
            "fastest_ms": round(challenge["challenger_fastest_ms"]),
        },
        "expires_at": challenge["expires_at"],
        "attempts": [
            {"username": r["username"], "average_ms": round(r["average_ms"]),
             "fastest_ms": round(r["fastest_ms"]), "won": bool(r["won"]), "created_at": r["created_at"]}
            for r in attempts
        ],
    }

@app.get("/daily")
def daily_challenge(player_id: str | None = None):
    challenge_date = utc_date()
    with closing(db()) as conn:
        total = conn.execute("""
            SELECT COUNT(*) AS total
            FROM daily_scores
            WHERE challenge_date = ?
        """, (challenge_date,)).fetchone()["total"]
        rows = conn.execute("""
            SELECT player_id, username, average_ms, fastest_ms, created_at
            FROM daily_scores
            WHERE challenge_date = ?
            ORDER BY average_ms ASC, created_at ASC
            LIMIT 100
        """, (challenge_date,)).fetchall()
        my_rank = None
        my_entry = None
        if player_id:
            me = conn.execute("""
                SELECT player_id, username, average_ms, fastest_ms, created_at
                FROM daily_scores
                WHERE challenge_date = ? AND player_id = ?
            """, (challenge_date, player_id)).fetchone()
            if me:
                my_entry = {
                    "player_id": me["player_id"],
                    "username": me["username"],
                    "average_ms": me["average_ms"],
                    "fastest_ms": me["fastest_ms"],
                    "created_at": me["created_at"],
                }
                my_rank = conn.execute("""
                    SELECT COUNT(*) + 1
                    FROM daily_scores
                    WHERE challenge_date = ?
                      AND (
                          average_ms < ?
                          OR (
                              average_ms = ?
                              AND created_at < ?
                          )
                      )
                """, (
                    challenge_date,
                    me["average_ms"],
                    me["average_ms"],
                    me["created_at"],
                )).fetchone()[0]
    return {
        "challenge_date": challenge_date,
        "challenge_version": DAILY_CHALLENGE_VERSION,
        "total_players": total,
        "my_rank": my_rank,
        "my_entry": my_entry,
        "entries": [
            {
                "rank": i + 1,
                "player_id": row["player_id"],
                "username": row["username"],
                "average_ms": row["average_ms"],
                "fastest_ms": row["fastest_ms"],
                "created_at": row["created_at"],
            }
            for i, row in enumerate(rows)
        ],
    }
@app.get("/leaderboard")
def leaderboard(limit: int = 100):
    limit = max(1, min(limit, 100))
    with closing(db()) as conn:
        # Each player appears once, using their best historical score.
        # Username comes from the score itself, so old leaderboard entries
        # keep the display name that was used when that score was achieved.
        rows = conn.execute("""
            SELECT player_id, username, average_ms, fastest_ms, created_at
            FROM (
                SELECT
                    player_id,
                    username,
                    average_ms,
                    fastest_ms,
                    created_at,
                    ROW_NUMBER() OVER (
                        PARTITION BY player_id
                        ORDER BY average_ms ASC, created_at ASC, id ASC
                    ) AS rn
                FROM scores
            )
            WHERE rn = 1
            ORDER BY average_ms ASC, created_at ASC
            LIMIT ?
        """, (limit,)).fetchall()
        total = conn.execute("""
            SELECT COUNT(DISTINCT player_id)
            FROM scores
        """).fetchone()[0]
    return {
        "entries": [
            {
                "rank": i + 1,
                "player_id": row["player_id"],
                "username": row["username"],
                "average_ms": row["average_ms"],
                "fastest_ms": row["fastest_ms"],
                "created_at": row["created_at"],
            }
            for i, row in enumerate(rows)
        ],
        "total_players": total,
    }
@app.get("/players/{player_id}/rank")
def player_rank(player_id: str):
    with closing(db()) as conn:
        me = conn.execute("""
            SELECT player_id, username, average_ms, fastest_ms
            FROM player_best WHERE player_id = ?
        """, (player_id,)).fetchone()

        if not me:
            return {"rank": None, "total_players": conn.execute("SELECT COUNT(*) FROM player_best").fetchone()[0]}

        rank = conn.execute("""
            SELECT COUNT(*) + 1 FROM player_best
            WHERE average_ms < ?
        """, (me["average_ms"],)).fetchone()[0]
        total = conn.execute("SELECT COUNT(*) FROM player_best").fetchone()[0]

        next_player = conn.execute("""
            SELECT username, average_ms
            FROM player_best
            WHERE average_ms > ?
            ORDER BY average_ms ASC, created_at ASC
            LIMIT 1
        """, (me["average_ms"],)).fetchone()

    return {
        "rank": rank,
        "total_players": total,
        "username": me["username"],
        "average_ms": round(me["average_ms"]),
        "fastest_ms": round(me["fastest_ms"]),
        "gap_to_next_ms": round(next_player["average_ms"] - me["average_ms"]) if next_player else 0,
        "next_username": next_player["username"] if next_player else None,
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)




