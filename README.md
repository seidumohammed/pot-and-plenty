# Pot & Plenty

A meal planner that turns a week of recipes into one shopping list. You choose meals and say how many people are eating. The app adds up the ingredients and takes away what is already at home.

**Live site:** https://pot-and-plenty.onrender.com. It sleeps when nobody uses it, so the first page can take up to a minute.

Accounts are not open to the public yet. The steps left are in [docs/open-accounts.md](docs/open-accounts.md).

**Status:** stages 1 to 6 of 8 are built: the ingredient reader, the recipes, accounts with households, the week plan with its shopping list, what it takes to open accounts to the public, and ticking the list in a shop without a signal. See [PLAN.md](PLAN.md). How it was put online is in [docs/go-live.md](docs/go-live.md).

## What works now

- 40 original recipes, with search by dish, cuisine or ingredient. "Eggplant" finds aubergine
- Change how many people are eating, and every amount changes with it
- Copy a recipe's ingredients with one click, for the number of people on show
- A week plan. Choose meals for each day and say how many people are eating
- One shopping list for the week, in the order of a shop. "2 onions", "half an onion" and "220 g onions" become one line
- The sum behind every line: which meals need it, what was converted and how it was rounded
- A shopping list that opens and can be ticked without a signal, and that two people can share
- Accounts that begin with a confirmed email address, a way back in after a forgotten password, and a button that deletes everything
- A backup script that restores each copy and checks it (`ops`)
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
| `server/kitchen` | The reader, units, foods, weights and the adding-up rules (`basket.py`). It does not use Flask |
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

Some tests open two real browsers. Run `playwright install chromium` once, or set `BROWSER_CHANNEL` to `msedge` or `chrome` to use a browser you already have.

## Credits

- Typical weights: U.S. Department of Agriculture, Agricultural Research Service. FoodData Central, SR Legacy. Public domain.
- Fonts: Bricolage Grotesque and Atkinson Hyperlegible. Their licences are in `server/app/static/fonts`.
- HTMX: its licence is in `server/app/static/vendor`.
