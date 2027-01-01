#!/bin/sh
# Applies the pending database migrations, then starts the app. One instance runs locally, so no
# migration lock is needed.
set -e

alembic upgrade head

exec "$@"
