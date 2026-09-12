import sqlite3
c = sqlite3.connect("reaction_rush.db")
c.row_factory = sqlite3.Row
rows = c.execute("""
SELECT
    s.player_id,
    p.username,
    s.average_ms,
    s.fastest_ms,
    s.created_at
FROM scores s
JOIN players p ON p.player_id = s.player_id
ORDER BY s.average_ms ASC
""").fetchall()
print("=== SCORES ===")
for r in rows:
    print(
        "username=", r["username"],
        "| player_id=", r["player_id"],
        "| avg=", r["average_ms"],
        "| fastest=", r["fastest_ms"],
        "| created=", r["created_at"]
    )
c.close()
