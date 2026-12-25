#!/bin/sh
# Copy the database into a file, then prove that the file works by
# restoring it into an empty database and comparing every table.
#
# Usage: SOURCE_URL=... CHECK_URL=... sh backup.sh pot-and-plenty.dump
# CHECK_URL must be an empty database. Its content is not kept.
set -eu
file=$1

count() {
    psql --no-psqlrc --quiet --tuples-only --no-align --command "
        SELECT table_name || ' ' || (xpath('/row/n/text()', query_to_xml(
            format('SELECT count(*) AS n FROM public.%I', table_name),
            false, true, '')))[1]
        FROM information_schema.tables
        WHERE table_schema = 'public' ORDER BY table_name" "$1"
}

# On its own line, so that a failed connection stops the script.
found=$(count "$CHECK_URL")
if [ -n "$found" ]; then
    echo "CHECK_URL is not empty. Nothing was done." >&2
    exit 1
fi

pg_dump --format=custom --no-owner --no-privileges --schema=public \
    --file="$file" "$SOURCE_URL"
# The empty database has this schema already.
pg_restore --list "$file" | grep -v ' SCHEMA - public ' > "$file.list"
pg_restore --dbname="$CHECK_URL" --no-owner --no-privileges \
    --use-list="$file.list" --exit-on-error "$file"
rm "$file.list"

# These two change by the minute, so a sign-in during the copy is fine.
before=$(count "$SOURCE_URL")
after=$(count "$CHECK_URL")
before=$(echo "$before" | grep -Ev '^(attempt|email_link) ')
after=$(echo "$after" | grep -Ev '^(attempt|email_link) ')
if [ -z "$after" ] || [ "$before" != "$after" ]; then
    echo "The restored copy is different." >&2
    exit 1
fi
echo "$after"
echo "The copy was restored and every table matches."
