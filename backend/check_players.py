import sqlite3
c = sqlite3.connect("reaction_rush.db")
c.row_factory = sqlite3.Row
rows = c.execute("""
SELECT player_id, username, created_at, updated_at
FROM players
ORDER BY updated_at DESC
""").fetchall()
print("=== PLAYERS ===")
for r in rows:
    print(
        "username=", r["username"],
        "| player_id=", r["player_id"],
        "| created=", r["created_at"],
        "| updated=", r["updated_at"]
    )
c.close()
