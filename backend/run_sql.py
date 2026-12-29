import sqlite3
import sys

db = sqlite3.connect("care.db")
db.execute("PRAGMA busy_timeout = 5000")   # wait up to 5s if locked

for stmt in sys.argv[1:]:
    cur = db.execute(stmt)
    if cur.description:
        cols = [d[0] for d in cur.description]
        print(" | ".join(cols))
        for row in cur.fetchall():
            print(" | ".join(str(v) for v in row))
    else:
        print("OK, rows affected:", cur.rowcount)

db.commit()
db.close()