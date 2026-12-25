# Pot & Plenty: meal planner and shopping list

Status: approved on 24 December 2026, with the name Pot & Plenty. Stages 1 to 6 are built. The site has been live since 25 December 2026 at https://pot-and-plenty.onrender.com. On 25 December 2026 the goal changed: this is now a real app for the public, without a demo. Accounts open on the live site once the steps in [docs/open-accounts.md](docs/open-accounts.md) are done. Stage 7 has not started.

Pot & Plenty helps a household decide what to cook and what to buy. You choose meals for the week and say how many people are eating. The app adjusts each recipe, adds up the ingredients, takes away what is already at home and gives you one shopping list.

The sample recipes are written for this app.

## Who uses it

| Person | What they do | How they get in |
|---|---|---|
| Visitor | Reads the sample recipes and tries the ingredient reader | No account |
| Household member | Adds recipes, plans meals, updates the cupboard, shops from the list | Account |
| Household owner | Everything a member does, plus inviting and removing people | Account |

Each household's recipes, plans and lists are private. A person belongs to one household at a time.

## Why this product

- **It looks simple and is not.** Everyone understands a shopping list, but "2 onions", "half an onion" and "220 g onions" must become one line.
- **It can be measured.** We can test how many ingredient lines the app reads correctly and publish the result.
- **It suits Flask.** The main work is plain Python, and Flask adds a small web app around it.

## What it must prove

| Claim | Proof |
|---|---|
| It reads ingredients well | Accuracy on 100 hand-checked lines that were never used while writing the rules |
| Every total can be explained | Each line on the list opens to show the meals and sums behind it |
| Amounts are added correctly | Tests with generated data, such as checking that the order of meals never changes a total |
| Ticks are never lost | A browser test with two phones, one of them offline |
| Households stay private | Tests that try to open and change another household's data |

## The hardest problem: turning recipes into one list

One week has three meals that use onions:

| Meal | The recipe says | Recipe serves | Cooking for | Needed |
|---|---|---|---|---|
| Curry | 2 onions | 4 | 4 | 2 onions |
| Soup | 1 onion, finely chopped | 6 | 3 | Half an onion |
| Stew | 220 g onions | 4 | 4 | About 2 onions, at 110 g each |

That makes four and a half onions. One is already at home, so three and a half are needed. The list says **4 onions**, marked "about" because one amount was converted from grams.

The rules:

1. **Keep the original words.** The app stores the line as it was typed, next to what it understood.
2. **Ask when unsure.** A line the app cannot read is shown to the person to correct. It is never guessed in silence or dropped.
3. **Add exact fractions.** A third of a cup is stored as one third, not 0.33.
4. **Round once, at the end.** Rounding each meal first would buy too much. Things sold whole are rounded up.
5. **Convert only with a known weight.** A cup of flour and a cup of sugar weigh different amounts. Without a weight for that food, the list shows two separate amounts.
6. **Mark estimates.** Any total that used a typical weight says "about".
7. **Do not merge doubtful matches.** "Spring onion" is not "onion", and "coconut milk" is not "milk".

### Awkward lines and what happens to them

| Line | What the app does |
|---|---|
| `2-3 carrots` | Uses 3, so there is enough |
| `1 (400 g) tin chopped tomatoes` | One tin of 400 g, not 400 tins |
| `1½ cups flour` | One and a half cups, turned into grams for flour |
| `salt to taste` | Listed without an amount |
| `1 onion or 2 shallots` | Uses the first choice and shows the other as a note |
| `juice of 1 lemon` | Buys one lemon |

Cups and spoons differ between countries. Each recipe records whether it uses metric or US measures. Metric is the starting choice.

## How the ingredient reader is built and tested

We write the reader ourselves, as a set of clear rules, because explaining it is the main value of the project.

1. Write 300 ingredient lines in many styles and record the right answer for each.
2. Use 200 while building. Lock away the other 100 until the reader is finished.
3. Count a line as correct only if the amount, unit and food are all right.
4. Run the free `ingredient-parser-nlp` library on the same 100 lines and publish both results, even if the library wins.

The aim was at least 90 of the 100 locked lines, and no wrong answer shown as certain. The result was 100, and 98 for the library. [docs/accuracy.md](docs/accuracy.md) explains why this looks better than it is. Since we write the lines ourselves, the case study must say that real recipes may be harder.

If the library does much better, we discuss using it inside the app. It must also fit in the server's memory.

## Shopping after the plan changes

Someone buys 4 onions, then another meal is added at home. The list must not lose the tick or hide the new need.

- A tick records how much there is enough for, not only that the line is done. The largest tick counts, so repeats and late ticks change nothing.
- If the plan later needs 6, the line returns as "2 more onions".
- If the plan later needs 3, the line stays ticked. The extra one goes to the cupboard, once stage 7 adds it.
- From stage 7: when shopping is finished, bought items move to the cupboard once, even if the button is pressed twice.

**Poor signal in the shop:** the list opens and can be ticked without internet. Each tick has its own reference and is sent when the signal returns, so sending it twice changes nothing. If two people tick the same line, it counts as bought once, and the list shows who ticked it.

## Suggesting meals from what is at home

Recipes are ranked by simple rules the person can see:

1. Those that use food marked "use soon" come first.
2. Then those with the fewest things left to buy.
3. Meals cooked in the last two weeks move down.

Water, salt, pepper and oil are not counted as missing. Every suggestion gives its reason, such as "Uses your spinach. You need to buy 2 things." No paid service is used.

## Technology

| Part | Choice | Reason |
|---|---|---|
| Web app | Flask, Python 3.12 | The framework chosen for this project. It is small, so we choose and explain each added part |
| Pages | Jinja templates with HTMX | Pages are built on the server, and small parts update without a full reload |
| Offline list | A small amount of JavaScript and a service worker | Only the shopping list needs to work offline |
| Database | PostgreSQL, SQLAlchemy, Alembic | Reliable links between recipes, plans and lists, with tracked database changes |
| Sign-in | Flask-Login, with Argon2 for passwords | Well-known parts instead of home-made security |
| Forms | Flask-WTF | Checks input and blocks forged form requests |
| Food weights | A table of 280 foods | Based on USDA FoodData Central, which is public domain. It gets a credit in the app |
| Tests | Pytest, Hypothesis, Playwright | Normal tests, generated tests and real browser tests |
| Hosting | One Docker image on Render, database on Neon | The same approach as Tidebill |

The ingredient reader and the sums live in their own Python package that does not import Flask. They can be tested without a web server or database, and used again elsewhere.

Exact versions are chosen when stage 1 starts. Python follows PEP 8, checked by Ruff from the first commit.

**Local setup:** the app runs on port 8100. The suggested port, 8090, is already set aside for another project on this computer. The databases are `potandplenty_dev` and `potandplenty_test` on the existing PostgreSQL server at port 5441. No other database is touched.

**To check early**

- **Food weights:** settled in stage 1. The older USDA file, SR Legacy, covers far more everyday foods than the newer one, so all 219 weights come from it. Any weight it lacks is left out, never invented.
- **Free servers sleep:** Render's free servers stop after a quiet period and lose saved files. The app stores nothing on the server's disk, and no rule depends on a job running on time.

## What is stored

| Record | What it holds |
|---|---|
| Household, member, invitation | Who belongs together and who may invite |
| Food, other names, weights | "Aubergine" and "eggplant" as one food, with grams per cup or per piece |
| Recipe, ingredient line | The method, servings, original words and the app's reading |
| Correction | A household's fix, remembered for the next time it types the same line |
| Planned meal | A date, a recipe and the number of people |
| Cupboard item | A food, an amount if known, and a "use soon" mark |
| Shopping list, line, tick | What to buy, which meals need it, what was bought and by whom |

A planned meal keeps its own copy of the ingredients. Editing a recipe later asks whether to update meals already planned.

## Stages

Each stage ends with passing tests, a browser check at desktop and phone size, and interview notes.

| Stage | What gets built | Main skill shown |
|---|---|---|
| 1. Ingredient reader | The 300 lines, the reader, units, food weights, and one page where you paste ingredients and see the result | Text processing, testing, clean Python design |
| 2. Recipes and go live | Recipe pages, adding and correcting a recipe, changing servings, search, first live version | Flask structure, forms, database design, deployment |
| 3. Accounts and households | Sign-up, sign-in, invitations, private data | Security and data separation |
| 4. Week plan and list | Weekly calendar, one combined list, an explanation for each line | The hardest logic in the project |
| 5. Open to the public | Confirming an email address, "forgot password", deleting an account and its data, a privacy page, limits on sign-ups, backups and error alerts | Looking after real users and their data |
| 6. In the shop | Ticking, offline use, two people at once, changes after buying | Offline design and conflict handling |
| 7. Cupboard and suggestions | What is at home, "use soon", ranked meal ideas | Ranking and SQL |
| 8. Finish | Accessibility, speed and security checks, case study | Running a finished product |

The site has been online since stage 2. Until the steps in `docs/open-accounts.md` are done, accounts stay closed there: visitors can browse recipes, change servings and try the ingredient reader, but nothing they type is saved.

## Rules that hold in every stage

- The server works out every amount. Totals sent by the browser are ignored.
- Every database query for private data is limited to the signed-in person's household.
- Invitation links work once, expire after seven days and cannot be guessed.
- Recipe text is shown as plain text, so pasted code cannot run.
- Recipe length and the number of lines are limited, so one paste cannot slow the site.
- The app never says a meal is safe for someone with an allergy. Each recipe tells people to check the packet.

## Opening to the public

Accounts open only when all of this works:

- People confirm their email address, and can set a new password if they forget it.
- Anyone can delete their account. If nobody else is in the household, its recipes and plans go too.
- A privacy page says what is stored, why, where, and how to have it removed.
- Sign-ups and emails are limited, so nobody can flood the site or use it to send unwanted mail.
- The database has a backup that has been restored once as a test.
- The owner of the site is told when something breaks.

The code for all of this is ready. It needs an account with an email service, Brevo, and a private repository for backups. A web address of our own and a server that does not sleep are worth paying for once people rely on it.

## Design

**Idea:** a kitchen notepad that does the sums. Pages are plain and easy to read from a worktop, with large text and buttons.

**The memorable part:** tap any line on the shopping list and it opens into its sum. "4 onions" becomes curry 2, soup half, stew about 2, minus 1 at home, rounded up. It works by keyboard and without animation.

| Use | Colour | Contrast |
|---|---|---|
| Text | Aubergine black `#2B1A2F` on white | 16.3 to 1 |
| Quiet text | Dusk `#6A5670` on white | 6.6 to 1 |
| Buttons and links | Beetroot `#7A2456` on white | 9.5 to 1 |
| Highlight, such as "use soon" | Text on lime `#BFD94A` | 10.3 to 1 |
| Errors | Red `#A62B1F` on white | 7.0 to 1 |
| Success | Green `#2F6B3A` on white | 6.4 to 1 |
| Soft background | Pale leaf `#F3F5EA` | |

All text colours pass the 4.5 to 1 accessibility minimum. Meaning is never shown by colour alone.

**Type:** Bricolage Grotesque for headings and Atkinson Hyperlegible for everything else, served from our own site.

**Week page, on a computer**

```
+----------------------------------------------------------+
| Pot & Plenty     Week   Recipes   Cupboard   List (14)   |
+----------------------------------------------------------+
| Mon 4      Tue 5      Wed 6      Thu 7      Fri 8        |
| Curry      Soup       + Add      Stew       + Add        |
| for 4      for 3                 for 4                   |
+----------------------------------------------------------+
| Use soon: spinach                                        |
| Spinach pasta    Uses your spinach. Buy 2 things. [Add]  |
+----------------------------------------------------------+
```

**Shopping list, on a phone**

```
+------------------------------+
| Shopping list     5 of 14    |
| Offline. Ticks are saved.    |
+------------------------------+
| VEGETABLES                   |
| [ ] Onions          about 4  |
|     Curry              2     |
|     Soup               1/2   |
|     Stew         about 2     |
|     At home           -1     |
|     Rounded up from 3 1/2    |
| [x] Carrots              6   |
+------------------------------+
| TINS AND JARS                |
| [ ] Chopped tomatoes 2 x 400g|
+------------------------------+
```

## Name

**Pot & Plenty** is the suggested name. It is warm, easy to spell and says "cooking" at once.

Checked on 24 December 2026: `potandplenty.com` was not registered, the GitHub name `potandplenty` was not taken, and one web search found no food business with this name. This is not a trademark check. Do one before using the name for a real business.

`onionsum.com` and `twocupsmore.com` were also unregistered, and both GitHub names were free. "Ladle" was ruled out because several meal planners already use it.

## Not planned

Importing recipes from web addresses, recipe photos, calories and nutrition, prices, supermarket ordering, barcode scanning, languages other than English, a mobile app and payments.

Recipes can be pasted as text. Fetching any web address would bring security risks and questions about who owns the recipe.

## Sample data

About 40 recipes written for this project, 280 common foods. Recipes come from several cuisines. No recipe is copied from a book or website.

## Decisions for you

1. **Name:** Pot & Plenty, or another one.
2. **Measures:** metric as the starting choice, with US cups supported.
3. **Own reader:** we build the ingredient reader and compare it with the library, instead of using the library from the start.

Approving the plan accepts all three. Stage 1 starts only after that.
