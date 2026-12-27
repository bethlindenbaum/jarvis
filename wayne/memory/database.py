"""Local SQLite storage for Wayne."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

DATABASE_PATH = Path(__file__).resolve().parents[2] / "data" / "wayne.db"


def connect_database():
    """Open Wayne's database, creating it if needed. The caller must close it."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DATABASE_PATH)


def create_memories_table(connection):
    """Keep one current value per category and key."""
    connection.execute("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY,
            category TEXT NOT NULL,
            key TEXT NOT NULL,
            value TEXT NOT NULL,
            source TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (category, key)
        )
    """)


def save_memory(connection, category, key, value):
    """Save a user-provided memory without replacing an existing one."""
    fields = (category.strip(), key.strip(), value.strip())
    if not all(fields):
        raise ValueError("Category, key and value cannot be blank.")
    with connection:
        cursor = connection.execute("""
            INSERT INTO memories (category, key, value, source)
            VALUES (?, ?, ?, 'user')
            ON CONFLICT(category, key) DO NOTHING
        """, fields)
    return cursor.rowcount == 1


def remember_new(category, key, value, *, correction, confirm):
    """Return False if a proposed change was rejected or could not be saved."""
    try:
        with closing(connect_database()) as db:
            create_memories_table(db)
            if save_memory(db, category, key, value):
                print(f"Saved memory: {category} / {key} = {value}")
                return True
            existing = db.execute(
                "SELECT value FROM memories WHERE category = ? AND key = ?", (category, key)
            ).fetchone()
            if existing:
                old = existing[0]
                if old.casefold() == value.casefold():
                    return True
                if not correction and not confirm(key, old, value):
                    print("Persistent memory unchanged.")
                    return False
                if update_memory(db, category, key, value, expected=old):
                    print(f"Updated memory: {category} / {key} = {value}")
                    return True
            print("Memory changed elsewhere. Please retry.")
    except (OSError, sqlite3.Error) as error:
        print(f"Could not save memory: {error}")
    return False


def update_memory(connection, category, key, value, *, expected=None):
    """When confirming a change, only replace the value the user reviewed."""
    category, key, value = category.strip(), key.strip(), value.strip()
    if not category or not key or not value:
        raise ValueError("Category, key and value cannot be blank.")
    with connection:
        cursor = connection.execute("""
            UPDATE memories
            SET value = ?, source = 'user', updated_at = CURRENT_TIMESTAMP
            WHERE category = ? AND key = ? AND (? IS NULL OR value = ?)
        """, (value, category, key, expected, expected))
    return cursor.rowcount == 1


def delete_memory(connection, category, key, expected_value):
    """Remove only the memory matching both fields."""
    category, key = category.strip(), key.strip()
    if not category or not key:
        raise ValueError("Category and key cannot be blank.")
    with connection:
        cursor = connection.execute(
            "DELETE FROM memories WHERE category = ? AND key = ? AND value = ?",
            (category, key, expected_value),
        )
    return cursor.rowcount == 1


def has_memories_table(connection):
    # A database created by an earlier handoff can contain only the note.
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memories'"
    ).fetchone() is not None


def list_memories(connection):
    """Return saved memories in ID order."""
    if not has_memories_table(connection):
        return []
    return connection.execute("""
        SELECT id, category, key, value, source
        FROM memories
        ORDER BY id
    """).fetchall()


def show_memories(connection):
    memories = list_memories(connection)
    if not memories:
        print("No memories saved yet.")
    for memory_id, category, key, value, source in memories:
        print(f"[{memory_id}] {category} / {key} = {value} (source: {source})")


def inspect_memories():
    """Display saved facts locally without opening the database for writing."""
    if not DATABASE_PATH.exists():
        print("No memories saved yet.")
        return
    try:
        with closing(sqlite3.connect(DATABASE_PATH.as_uri() + "?mode=ro", uri=True)) as db:
            show_memories(db)
    except sqlite3.Error as error:
        print(f"Could not read saved memories: {error}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Manage Wayne's memory database.")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--save", nargs=3, metavar=("CATEGORY", "KEY", "VALUE"),
                         help="Save a new memory without overwriting an existing one.")
    actions.add_argument("--list", action="store_true", help="Show all saved memories.")
    actions.add_argument("--update", nargs=3, metavar=("CATEGORY", "KEY", "VALUE"),
                         help="Change the value of an existing memory.")
    actions.add_argument("--delete", nargs=2, metavar=("CATEGORY", "KEY"),
                         help="Permanently delete one memory after confirmation.")
    args = parser.parse_args()
    connection = connect_database()
    try:
        print(f"Connected to {DATABASE_PATH}")
        create_memories_table(connection)
        print("Memories table ready.")
        if args.save:
            if save_memory(connection, *args.save):
                print("Memory saved.")
            else:
                print("That category and key already exist. Nothing changed.")
        elif args.update:
            if update_memory(connection, *args.update):
                print("Memory updated.")
            else:
                print("Memory not found. Nothing changed.")
        elif args.delete:
            category, key = (field.strip() for field in args.delete)
            row = connection.execute(
                "SELECT value FROM memories WHERE category = ? AND key = ?",
                (category, key),
            ).fetchone()
            if row is None:
                print("Memory not found. Nothing changed.")
            else:
                print(f"{category} / {key} = {row[0]}")
                try:
                    answer = input("Permanently delete this memory? Type yes to confirm: ")
                except EOFError:
                    answer = ""
                if answer.strip().lower() != "yes":
                    print("Deletion cancelled.")
                elif delete_memory(connection, category, key, row[0]):
                    print("Memory deleted.")
                else:
                    print("Memory changed or disappeared. Nothing deleted.")
        elif args.list:
            show_memories(connection)
    except ValueError as error:
        parser.error(str(error))
    finally:
        connection.close()
    print("Connection closed.")
