#!/bin/bash
# Scheduler Entrypoint Script

set -e

echo "Starting CFO Dashboard Scheduler..."

# Wait for PostgreSQL to be ready
echo "Waiting for PostgreSQL at $POSTGRES_HOST:$POSTGRES_PORT..."
while ! nc -z "$POSTGRES_HOST" "$POSTGRES_PORT"; do
  sleep 2
done
echo "PostgreSQL is ready!"

# Wait for Cube.js to be ready
echo "Waiting for Cube.js at $CUBEJS_HOST:$CUBEJS_PORT..."
while ! nc -z "$CUBEJS_HOST" "$CUBEJS_PORT"; do
  sleep 2
done
echo "Cube.js port is open!"

# Additional check for Cube.js readiness endpoint
echo "Checking Cube.js readiness..."
while true; do
  if curl -f -s "http://$CUBEJS_HOST:$CUBEJS_PORT/readyz" > /dev/null; then
    echo "Cube.js is ready!"
    break
  fi
  echo "Cube.js not ready yet, waiting..."
  sleep 5
done

# Run initial data generation if tables are empty
echo "Checking if initial data load is needed..."
python -c "
import psycopg2
import os
conn = psycopg2.connect(
    host=os.getenv('POSTGRES_HOST', 'postgres'),
    port=os.getenv('POSTGRES_PORT', '5432'),
    database=os.getenv('POSTGRES_DB', 'cfo_dashboard'),
    user=os.getenv('POSTGRES_USER', 'cfo_user'),
    password=os.getenv('POSTGRES_PASSWORD', 'cfo_password')
)
cur = conn.cursor()
cur.execute('SELECT COUNT(*) FROM fact_budget')
count = cur.fetchone()[0]
cur.close()
conn.close()
if count == 0:
    print('INITIAL_LOAD_NEEDED')
    exit(0)
else:
    print('DATA_EXISTS')
    exit(1)
" && python scheduler/jobs/data_generation.py

# Start the APScheduler
echo "Starting APScheduler..."
exec python scheduler/main.py