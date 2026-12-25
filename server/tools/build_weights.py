"""Copy food weights from the USDA files into weights.csv.

Download the "SR Legacy" CSV files from FoodData Central and unpack
them. Then run from the server folder:
    python -m tools.build_weights path/to/unpacked/files
"""

import csv
import sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).parent
OUTPUT = HERE.parent / "kitchen" / "data" / "weights.csv"


def read_portions(folder):
    """Return {(food number, portion): grams for one of them}."""
    portions = {}
    with (folder / "food_portion.csv").open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            amount = Fraction(row["amount"])
            if not amount:
                continue  # A few rows in the file say 0 portions.
            grams = Fraction(row["gram_weight"]) / amount
            portions[row["fdc_id"], row["modifier"]] = grams
    return portions


def read_names(folder):
    """Return {food number: the name USDA gives it}."""
    with (folder / "food.csv").open(encoding="utf-8") as file:
        return {
            row["fdc_id"]: row["description"] for row in csv.DictReader(file)
        }


def build(folder):
    """Return the rows for weights.csv."""
    portions, names = read_portions(folder), read_names(folder)
    rows, missing = [], []
    lines = (HERE / "weights_map.txt").read_text(encoding="utf-8")
    for line in lines.splitlines():
        if not line or line.startswith("#"):
            continue
        food, unit, number, portion = (
            part.strip() for part in line.split("|")
        )
        grams = portions.get((number, portion))
        if grams is None:
            missing.append(line)
            continue
        # Four figures are plenty for a typical weight.
        rows.append([food, unit, f"{float(grams):.4g}", number, names[number]])
    if missing:
        raise SystemExit("Not in the USDA file:\n" + "\n".join(missing))
    return rows


def main():
    """Write weights.csv."""
    rows = build(Path(sys.argv[1]))
    with OUTPUT.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["food", "unit", "grams", "usda_id", "usda_name"])
        writer.writerows(rows)
    print(f"Wrote {len(rows)} weights to {OUTPUT.name}")


if __name__ == "__main__":
    main()
