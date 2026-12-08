#!/bin/bash
# PostgreSQL Post-Init Permissions Script
# Note: Docker's PostgreSQL entrypoint already executes 01_*.sql..04_*.sql in alphabetical order.

set -e

echo "Granting permissions to $POSTGRES_USER..."

psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO $POSTGRES_USER;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO $POSTGRES_USER;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO $POSTGRES_USER;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO $POSTGRES_USER;
"

echo "Permissions granted to $POSTGRES_USER"
