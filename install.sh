#!/bin/bash
# Orca Installation Script
#
# This script:
# 1. Creates a Python virtual environment
# 2. Installs Orca as a package
# 3. Sets up the 'claude orca' alias
# 4. Provides instructions for Full Disk Access

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "========================================"
echo "  Orca Installation"
echo "========================================"
echo ""

# Check for Python 3.11+
PYTHON=""
for py in python3.12 python3.11 python3; do
    if command -v "$py" &> /dev/null; then
        version=$("$py" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
        major=$(echo "$version" | cut -d. -f1)
        minor=$(echo "$version" | cut -d. -f2)
        if [[ "$major" -ge 3 && "$minor" -ge 11 ]]; then
            PYTHON="$py"
            break
        fi
    fi
done

if [[ -z "$PYTHON" ]]; then
    echo "Error: Python 3.11+ is required"
    exit 1
fi

echo "Using Python: $PYTHON ($($PYTHON --version))"
echo ""

# Create virtual environment
if [[ ! -d ".venv" ]]; then
    echo "Creating virtual environment..."
    $PYTHON -m venv .venv
fi

# Activate and install
echo "Installing Orca..."
source .venv/bin/activate
pip install --upgrade pip -q
pip install -e . -q

echo ""
echo "Orca installed successfully!"
echo ""

# Create config if missing
if [[ ! -f "config.toml" ]]; then
    if [[ -f "config.example.toml" ]]; then
        cp config.example.toml config.toml
        echo "Created config.toml from example."
        echo "Please edit config.toml to set your iMessage recipient."
        echo ""
    fi
fi

# Initialize database
echo "Initializing database..."
orca init-db

echo ""
echo "========================================"
echo "  Setup 'claude orca' Command"
echo "========================================"
echo ""
echo "Add this to your ~/.zshrc or ~/.bashrc:"
echo ""
echo "  # Orca - Claude with iMessage integration"
echo "  export PATH=\"$SCRIPT_DIR/bin:\$PATH\""
echo "  alias 'claude orca'='claude-orca'"
echo ""
echo "Or run this command:"
echo ""
echo "  echo 'export PATH=\"$SCRIPT_DIR/bin:\$PATH\"' >> ~/.zshrc"
echo "  echo \"alias 'claude orca'='claude-orca'\" >> ~/.zshrc"
echo "  source ~/.zshrc"
echo ""
echo "========================================"
echo "  Grant Full Disk Access"
echo "========================================"
echo ""
echo "For iMessage reading to work, grant Full Disk Access to Terminal:"
echo ""
echo "1. Open System Preferences > Privacy & Security > Full Disk Access"
echo "2. Click + and add Terminal (or iTerm/your terminal app)"
echo "3. Restart your terminal"
echo ""
echo "========================================"
echo "  Configuration"
echo "========================================"
echo ""
echo "Edit config.toml to set your iMessage recipient:"
echo ""
echo "  [imessage]"
echo "  recipient = \"+1234567890\"  # Your phone number"
echo "  enabled = true"
echo ""
echo "========================================"
echo "  Usage"
echo "========================================"
echo ""
echo "  claude-orca              # Start Claude with iMessage integration"
echo "  claude-orca --help       # Show Claude Code help"
echo "  orca watcher status      # Check iMessage watcher status"
echo ""
echo "Done!"
