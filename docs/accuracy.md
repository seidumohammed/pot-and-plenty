# How well does it read ingredients?

Measured on 24 December 2026, on 100 lines that were written and locked before the reader existed.

| Reader | Right | Different answer |
|---|---|---|
| Pot & Plenty | 100 of 100 | 0 |
| `ingredient-parser-nlp` 2.11.0 | 98 of 100 | 2 |

A line is right only if the amount, the unit and the food all match. For three lines (two foods at once, an unknown food and a heading) the right answer is to ask.

The library missed "half a red cabbage" and read "salt and freshly ground black pepper" as salt only.

## Why this looks better than it is

- **One author.** The same person wrote the lines, the food list and the rules. The locked lines contain the styles that person thought of.
- **Known foods.** Almost every line uses a food that is on our list. Real recipes will use others. Our reader asks about those, but the library can read them.
- **Home advantage.** The answers follow our conventions, such as "one tin" for "400 g tin". The library had to be translated into that form, and the translation was adjusted using the practice lines.
- **Small difference.** Two lines in 100 do not show that one reader is better than the other.

The fair summary: our reader is reliable on common foods written in common ways, and it asks when it is unsure. The library knows far more foods.

## What the score did not catch

Before opening the locked lines, we tried about 80 awkward lines from neither set. The reader had scored 200 of 200 on the practice lines, yet it still gave wrong answers without asking. Examples:

- "1 tsp pepper" was read as a bell pepper
- "2 eggs plus 1 yolk" lost the yolk
- "100g grape leaves" was read as grapes
- "1.000 g flour" was read as 1 gram

All four are fixed and have tests.

## Known limits

- "1 tsp coriander" is read as the fresh herb. It could mean the ground spice.
- "3 or 4 onions" uses 4, so there is enough.
- "1 onion or 2 shallots" always uses the first choice.

## What would be stronger

Fifty lines from recipes the author has never seen, chosen and answered by someone else.

## Run it again

From the `server` folder:

```
python -m tools.score tests/lines/practice.txt
python -m tools.score tests/lines/locked.txt
```

The library needs an environment of its own: `pip install ingredient-parser-nlp==2.11.0`, then `python -m tools.compare tests/lines/locked.txt`. A test checks that the locked answers have not been edited.
