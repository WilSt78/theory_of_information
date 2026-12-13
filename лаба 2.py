from pathlib import Path
import sqlite3
import hashlib
from collections import Counter

BASE_DIR = Path(__file__).resolve().parent

INPUT_FILE = BASE_DIR / "result.txt"
DATABASE = BASE_DIR / "markov.db"

MAX_ORDER = 13
BATCH_SIZE = 1_000_000

ALPHABET = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя., !?"


def read_text():

    with open(INPUT_FILE, "r", encoding="utf-8") as file:
        text = file.read().lower()

    invalid = set(text) - set(ALPHABET)

    if invalid:
        raise ValueError(
            f"Недопустимые символы: {invalid}"
        )
    return text


def create_connection():

    conn = sqlite3.connect(DATABASE)

    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA temp_store = FILE")
    conn.execute("PRAGMA cache_size = -1048576")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS completed_orders (
            order_number INTEGER PRIMARY KEY
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)

    conn.commit()

    return conn


def check_source(conn, text):

    source_hash = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    row = conn.execute("""
        SELECT value
        FROM metadata
        WHERE key = 'source_hash'
    """).fetchone()

    if row is None:

        conn.execute("""
            INSERT INTO metadata (key, value)
            VALUES ('source_hash', ?)
        """, (source_hash,))

        conn.commit()

    elif row[0] != source_hash:

        raise ValueError("Исходный текст изменился.")


def create_table(conn, order):

    table = f"markov_{order}"

    conn.execute(f"""
        DROP TABLE IF EXISTS {table}
    """)

    conn.execute(f"""
        CREATE TABLE {table} (
            context TEXT NOT NULL,
            symbol TEXT NOT NULL,
            count INTEGER NOT NULL,
            probability REAL,

            PRIMARY KEY (context, symbol)
        ) WITHOUT ROWID
    """)

    conn.commit()


def calculate_counts(conn, text, order):

    table = f"markov_{order}"

    total = len(text) - order

    query = f"""
        INSERT INTO {table}
            (context, symbol, count)
        VALUES (?, ?, ?)

        ON CONFLICT (context, symbol)
        DO UPDATE SET
            count = count + excluded.count
    """

    for start in range(0, total, BATCH_SIZE):

        end = min(start + BATCH_SIZE, total)

        frequencies = Counter(
            text[i:i + order + 1]
            for i in range(start, end)
        )

        rows = (
            (sequence[:-1], sequence[-1], count)
            for sequence, count in sorted(
                frequencies.items()
            )
        )

        conn.executemany(query, rows)
        conn.commit()

        progress = end / total * 100

        print(
            f"\rПодсчёт частот: {progress:.2f}%",
            end="",
            flush=True
        )

    print()


def calculate_probabilities(conn, order):

    table = f"markov_{order}"

    conn.execute(f"""
        UPDATE {table} AS current
        SET probability = CAST(current.count AS REAL) / (
            SELECT SUM(other.count)
            FROM {table} AS other
            WHERE other.context = current.context
        )
    """)

    conn.commit()


def print_statistics(conn, order):

    table = f"markov_{order}"

    transitions, occurrences = conn.execute(f"""
        SELECT COUNT(*), SUM(count)
        FROM {table}
    """).fetchone()

    contexts = conn.execute(f"""
        SELECT COUNT(DISTINCT context)
        FROM {table}
    """).fetchone()[0]

    print(f"Уникальных контекстов: {contexts}")
    print(f"Уникальных переходов: {transitions}")
    print(f"Всего переходов: {occurrences or 0}")


def process_order(conn, text, order):

    completed = conn.execute("""
        SELECT 1
        FROM completed_orders
        WHERE order_number = ?
    """, (order,)).fetchone()

    if completed:
        print(f"Порядок {order} уже рассчитан.")
        return

    print("\n" + "=" * 50)
    print(f"цепь Маркова порядка {order}")
    print("=" * 50)

    create_table(conn, order)

    calculate_counts(conn, text, order)

    calculate_probabilities(conn, order)

    print_statistics(conn, order)

    conn.execute("""
        INSERT INTO completed_orders (order_number)
        VALUES (?)
    """, (order,))

    conn.commit()
    
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def main():

    text = read_text()

    if not text:
        print("Исходный файл пуст.")
        return

    conn = create_connection()

    try:

        check_source(conn, text)

        for order in range(MAX_ORDER + 1):

            process_order(conn, text, order)


    except KeyboardInterrupt:

        print("\nРабота остановлена пользователем.")
        print("Завершённые порядки сохранены.")

    finally:

        conn.close()


if __name__ == "__main__":
    main()
