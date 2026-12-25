# Opening accounts to the public

The code for this is ready, but sign-up stays closed until you finish these steps. Do them in order. Keep every key and address with a password out of chat, screenshots and files.

## 1. Email, with Brevo

Brevo was chosen because it sends over the web. Render's free plan blocks the usual mail ports. Its free plan allows 300 emails a day.

1. Decide which address people may write to. It is shown on the privacy page, so a new mailbox just for this app is better than your own.
2. Create a free account at brevo.com.
3. Under Senders, add that address and confirm it.
4. Under SMTP & API, create an API key called `pot-and-plenty`. Copy it straight into Render in step 2.

Without a web address of your own, Brevo swaps the sender for one of its own addresses, and more mail lands in spam. Buying a web address and adding it to Brevo fixes that. Do it before you invite many people.

## 2. Settings on Render

Open the service, then Environment, and add:

| Name | Value |
|---|---|
| `MAIL_KEY` | The Brevo API key |
| `MAIL_FROM` | The address you confirmed in Brevo |
| `CONTACT_NAME` | Who runs the site, for the privacy page |
| `CONTACT_EMAIL` | Where people can write, and where fault reports go |

Leave `ALLOW_ACCOUNTS` out for now.

## 3. Backups, in a private repository

A backup holds people's data, and anyone can download files made by a public repository. So backups need a private one.

1. Create a **private** GitHub repository called `pot-and-plenty-backups`.
2. Put `ops/backup.sh` in it, and `ops/backup.yml` as `.github/workflows/backup.yml`.
3. Under Settings, Secrets and variables, Actions, add a secret called `DATABASE_URL` with the Neon address that has connection pooling switched off.
4. On the Actions tab, start `backup` by hand. It must end with "The copy was restored and every table matches."

It then runs every night and keeps each copy for 14 days. It also opens the site, in case the site cannot report its own faults. GitHub emails you when a run fails.

To bring data back, download the file from the run, then restore it into an **empty** database:

```
pg_restore --no-owner --no-privileges --exit-on-error --dbname=ADDRESS pot-and-plenty.dump
```

## 4. Read the privacy page

Open `/privacy` and check that every line is true for you. It is written in plain words and is not legal advice.

## 5. Open the doors

1. On Render, add `ALLOW_ACCOUNTS` with the value `1`. If a setting from step 2 is missing, the new version refuses to start and the old one stays online.
2. Create an account with your own address. Check that the email arrives and the link starts with `https://pot-and-plenty.onrender.com`.
3. Try "Forgot your password?" as well.
4. Invite one person you know before you tell anybody else.

No email? Look at the site's log on Render for "An email was not sent". If it says 401, check the key, and check in Brevo whether unknown internet addresses are blocked from using it.

To close accounts again, remove `ALLOW_ACCOUNTS`. Nothing is deleted.

## Limits

| What | Limit |
|---|---|
| Tries at signing in | 10 in 15 minutes for each email address |
| Links for one address | 3 an hour of each kind |
| Links asked for from one network | 10 an hour |
| Emails with links, in all | 250 a day |
| Fault reports | One an hour for each fault, 10 a day |
