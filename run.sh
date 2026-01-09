#!/bin/bash
# Orca startup script

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Check for config
if [ ! -f "config.toml" ]; then
    echo "Error: config.toml not found"
    echo "Copy config.example.toml to config.toml and fill in your credentials"
    exit 1
fi

# Check for virtual environment
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

# Activate and install dependencies
source .venv/bin/activate
pip install -q -e .

# Initialize database if needed
python -c "from orca.config import load_config; from orca.database import init_db; load_config(); init_db()"

# Start the server
echo "Starting Orca..."
python -m orca.cli start "$@"
