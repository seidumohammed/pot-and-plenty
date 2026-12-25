"""Score the reader against hand-checked lines.

Run from the server folder:
    python -m tools.score tests/lines/practice.txt
"""

import sys
from fractions import Fraction
from pathlib import Path

from kitchen.reader import READ, read_line


def answers(path):
    """Yield (line, answer). The answer is None for "ask"."""
    for row in Path(path).read_text(encoding="utf-8").splitlines():
        if not row or row.startswith("#"):
            continue
        line, amount, unit, food = (p.strip() for p in row.split("|"))
        if amount == "ask":
            yield line, None
        else:
            value = Fraction(amount) if amount else None
            yield line, (value, unit, food)


def our_answer(line):
    """Return the reader's answer in the same form."""
    reading = read_line(line)
    if reading.status != READ:
        return None
    return reading.amount, reading.unit, reading.food.name


def score(path, read=our_answer):
    """Return (right, asked needlessly, wrong), each a list."""
    right, asked, wrong = [], [], []
    for line, expected in answers(path):
        got = read(line)
        if got == expected:
            right.append(line)
        elif got is None:
            asked.append((line, expected, got))
        else:
            wrong.append((line, expected, got))
    return right, asked, wrong


def show(answer):
    """Write an answer in a readable form."""
    if answer is None:
        return "ask"
    return " ".join(str(part) for part in answer)


def main():
    """Print the score and every line that was not right."""
    right, asked, wrong = score(sys.argv[1])
    total = len(right) + len(asked) + len(wrong)
    print(f"Right: {len(right)} of {total}")
    print(f"Asked when it could have answered: {len(asked)}")
    print(f"Wrong without asking: {len(wrong)}")
    for title, rows in (("ASKED", asked), ("WRONG", wrong)):
        for line, expected, got in rows:
            print(f"  {title}: {line}")
            print(f"     expected {show(expected)}, got {show(got)}")


if __name__ == "__main__":
    main()
