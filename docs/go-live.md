# Putting the site online

The site went live on 25 December 2026 at https://pot-and-plenty.onrender.com. The code is on GitHub, the database is on Neon and the site runs on Render, all on free plans. These are the steps that were used.

This computer has no Docker, so the live image has never been built here. A check on GitHub called `live-image` builds it, starts it and opens the pages. It passed on 25 December 2026.

## Steps

1. **GitHub.** Done: https://github.com/seidumohammed/pot-and-plenty. After each push, wait for both checks, `server` and `live-image`, to pass on the Actions tab.
2. **Neon.** Create a project called `pot-and-plenty` in Frankfurt. Copy its connection address with connection pooling switched off. The address contains a password, so keep it out of chat, screenshots and files.
3. **Render.** Choose New, then Blueprint, and pick the repository. When Render asks for `DATABASE_URL`, paste the Neon address there.
4. **Wait for the first start.** It creates the tables and adds the 40 recipes.

## Check the live site

- The home page shows 40 recipes.
- Searching for "eggplant" finds aubergine dishes.
- Changing the number of people changes the amounts.
- There is no "Sign in" or "Add a recipe" link, and `/sign-up` and `/recipes/new` say the page does not exist.
- `/healthz` answers `{"status":"ok"}`.

## Good to know

- The free server sleeps after a quiet period. The next visitor waits up to a minute.
- Leave `ALLOW_ACCOUNTS` unset on Render. It keeps sign-up, sign-in and adding recipes closed until the steps in `open-accounts.md` are done.
- Each start adds sample recipes that are missing. It never changes one that is already there.
