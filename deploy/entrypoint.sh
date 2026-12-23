#!/bin/sh
set -e

if [ ! -f /app/data/dictionary.json ] && [ -f /app/data_seed/dictionary.json ]; then
  cp /app/data_seed/dictionary.json /app/data/dictionary.json
fi

exec "$@"
