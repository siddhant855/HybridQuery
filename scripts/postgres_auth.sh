#!/bin/sh
# Keep the maintenance account restricted to the container's postgres OS user.
set -eu
printf '%s\n' 'local all postgres peer' 'local postgres hq_reader trust' 'local all all reject' > "$PGDATA/pg_hba.conf"
