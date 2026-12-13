import sqlite3
import random
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "markov.db"
MAX_ORDER = 13

ALPHABET = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя., !?"


def get_next_symbol(conn, text, order):

    order = min(order, len(text))

    while order >= 0:

        if order == 0:
            context = ""
        else:
            context = text[-order:]

        rows = conn.execute(f"""
            SELECT symbol, probability
            FROM markov_{order}
            WHERE context = ?
        """, (context,)).fetchall()

        if rows:

            symbols = []
            probabilities = []

            for symbol, probability in rows:
                symbols.append(symbol)
                probabilities.append(probability)

            return random.choices(
                symbols,
                weights=probabilities,
                k=1
            )[0]

        order -= 1



def generate_text(conn, text, order, length):

    for i in range(length):

        symbol = get_next_symbol(conn, text, order)

        text += symbol

    return text


def main():

    text = input("Введите начальный текст: ").lower()

    if set(text) - set(ALPHABET):
        print("Текст содержит недопустимые символы.")
        return
    order = int(input("Введите порядок цепи Маркова (0-13): "))
    if not 0 <= order <= MAX_ORDER:
        print("Недопустимый порядок цепи Маркова.")
        return

    length = int(input("Количество новых символов: "))

    if length < 0:
        print("Количество символов не может быть отрицательным.")
        return

    conn = sqlite3.connect(DATABASE)

    try:

        result = generate_text(conn, text, order, length)

        print("\nРезультат генерации:\n")
        print(result)

    finally:

        conn.close()


if __name__ == "__main__":
    main()