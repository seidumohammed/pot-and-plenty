# Pot & Plenty

A meal planner that turns a week of recipes into one shopping list. You choose meals and say how many people are eating. The app adds up the ingredients and takes away what is already at home.

**Live site:** https://pot-and-plenty.onrender.com. It sleeps when nobody uses it, so the first page can take up to a minute.

It is a portfolio project. The households are made up.

**Status:** stages 1 to 3 of 7 are built: the ingredient reader, the recipes, and accounts with households. The week plan and the shopping list come later. See [PLAN.md](PLAN.md). How it was put online is in [docs/go-live.md](docs/go-live.md).

## What works now

- 40 original recipes, with search by dish, cuisine or ingredient. "Eggplant" finds aubergine
- Change how many people are eating, and every amount changes with it
- Accounts and households. The recipes you add are seen only by the people you share a household with
- Invitation links that work once, for seven days
- Add, correct and delete your household's recipes, or copy a sample and change it
- A warning when two people edit the same recipe, so nobody's work is lost
- A page where you paste a recipe's ingredients
- Each line is split into an amount, a unit and a food
- Weights in grams for common foods, marked "about" when a typical weight was used
- Metric and US cups
- A line that is not clear is marked for you to check, never guessed in silence
- 280 foods with their other names, and 219 USDA weights covering 182 of them

The live site keeps accounts closed, so visitors there can read recipes but not add them.

It read 100 of 100 locked test lines correctly. [docs/accuracy.md](docs/accuracy.md) explains why real recipes will be harder.

## What is in each folder

| Folder | What is in it |
|---|---|
| `server/kitchen` | The reader, units, foods and weights. It does not use Flask |
| `server/app` | The Flask app: pages, forms, search, tables, and the rules for who sees what (`access.py`) |
| `server/migrations` | Changes to the database tables, in order |
| `server/seed` | The 40 recipes and the script that loads them |
| `scripts` | Creates the local databases |
| `server/tools` | Scoring, and the script that copies weights from the USDA files |
| `server/tests` | Tests, and the 300 checked lines |
| `docs` | Accuracy results and the steps for going live |

## Run it

You need Python 3.12 and PostgreSQL 16. The script below creates a user and two databases on a server at port 5441. To use another server, set `ADMIN_DATABASE_URL` first and change the address in `.env`.

```
cd server
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python ../scripts/dev_db.py
copy .env.example .env
alembic upgrade head
python -m seed.load
flask --app app run --port 8100
```

Then open http://localhost:8100.

## Check it

```
ruff check .
ruff format --check .
pytest
```

The tests use the `potandplenty_test` database and empty it as they go.

## Credits

- Typical weights: U.S. Department of Agriculture, Agricultural Research Service. FoodData Central, SR Legacy. Public domain.
- Fonts: Bricolage Grotesque and Atkinson Hyperlegible. Their licences are in `server/app/static/fonts`.
- HTMX: its licence is in `server/app/static/vendor`.
