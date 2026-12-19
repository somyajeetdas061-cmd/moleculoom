from __future__ import annotations

import hashlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.accounts import database_connection


def main() -> None:
    migrations = sorted((PROJECT_ROOT / "migrations").glob("*.sql"))
    connection = database_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "CREATE TABLE IF NOT EXISTS mm_schema_migrations ("
                "version VARCHAR(190) NOT NULL PRIMARY KEY, checksum CHAR(64) NOT NULL, "
                "applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP) "
                "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
            )
            for migration in migrations:
                sql = migration.read_text(encoding="utf-8")
                checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
                cursor.execute("SELECT checksum FROM mm_schema_migrations WHERE version=%s", (migration.name,))
                row = cursor.fetchone()
                if row:
                    if row["checksum"] != checksum:
                        raise RuntimeError(f"Applied migration changed: {migration.name}")
                    continue
                for statement in (part.strip() for part in sql.split(";")):
                    if statement:
                        cursor.execute(statement)
                cursor.execute("INSERT INTO mm_schema_migrations (version,checksum) VALUES (%s,%s)",
                               (migration.name, checksum))
                print(f"Applied {migration.name}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
