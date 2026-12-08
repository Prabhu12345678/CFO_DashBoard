#!/bin/bash
# Agent API Entrypoint Script

set -e

echo "Starting CFO Dashboard Agent API..."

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

# Wait for PostgreSQL to be ready
echo "Waiting for PostgreSQL at $POSTGRES_HOST:$POSTGRES_PORT..."
while ! nc -z "$POSTGRES_HOST" "$POSTGRES_PORT"; do
  sleep 2
done
echo "PostgreSQL is ready!"

# Wait for Redis Stack to be ready
echo "Waiting for Redis Stack at redis-stack:6379..."
while ! nc -z "redis-stack" "6379"; do
  sleep 2
done
echo "Redis Stack is ready!"

# Run database initialization
echo "Running database initialization..."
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
conn.autocommit = True
cur = conn.cursor()
cur.execute('SELECT 1')
print('Database connection verified')
cur.close()
conn.close()
"

# Start the FastAPI application
echo "Starting FastAPI server on port 8000..."
exec uvicorn agent.api:app --host 0.0.0.0 --port 8000 --workers 1