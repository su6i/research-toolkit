#!/bin/bash

# Research Toolkit Installer
# Supported OS: macOS, Linux (Debian/Ubuntu/Fedora/Arch)

set -e

echo "🚀 Starting Research Toolkit Installation..."

# 1. Detect OS
OS="$(uname -s)"
case "${OS}" in
    Linux*)     machine=Linux;;
    Darwin*)    machine=Mac;;
    *)          machine="UNKNOWN:${OS}"
esac

echo "💻 Detected OS: ${machine}"

# 2. Check/Install System Dependencies (ffmpeg, uv)
if [ "${machine}" == "Mac" ]; then
    if ! command -v brew &> /dev/null; then
        echo "❌ Homebrew not found. Please install Homebrew first."
        exit 1
    fi
    
    if ! command -v ffmpeg &> /dev/null; then
        echo "📦 Installing ffmpeg via Homebrew..."
        brew install -q ffmpeg
    fi
    
    if ! command -v uv &> /dev/null; then
        echo "⚡ Installing uv..."
        brew install -q uv
    fi

elif [ "${machine}" == "Linux" ]; then
    if ! command -v ffmpeg &> /dev/null; then
        echo "📦 Installing ffmpeg..."
        if command -v apt-get &> /dev/null; then
            sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg
        elif command -v dnf &> /dev/null; then
            sudo dnf install -y -q ffmpeg
        elif command -v pacman &> /dev/null; then
            sudo pacman -S --noconfirm -q ffmpeg
        fi
    fi
    
    if ! command -v uv &> /dev/null; then
        echo "⚡ Installing uv..."
        curl -LsSf https://astral.sh/uv/install.sh | sh -s -- -q
    fi
fi

# 3. Create Virtual Environment & Install Python Deps
echo "🐍 Setting up Python environment with uv..."

# Allow uv to handle venv creation if needed, or create standard venv
if [ ! -d ".venv" ]; then
    uv venv
fi

# Activate venv for the script duration to install deps
source .venv/bin/activate

echo "⬇️ Installing Python requirements..."
uv pip install -q --no-cache -r requirements.txt

echo "🎭 Installing Playwright browsers..."
uv run playwright install chromium firefox

# 4. Install shell completion
echo "setup autocompletion..."
if command -v register-python-argcomplete &> /dev/null; then
   # Just a hint for the user, modifying shell profiles automatically can be intrusive
   echo "✅ Installation Complete!"
   echo ""
   echo "To activate the environment, run:"
   echo "  source .venv/bin/activate"
   echo ""
   echo "To enable tab completion, run (or add to your ~/.zshrc or ~/.bashrc):"
   echo "  eval \"\$(register-python-argcomplete main.py)\""
else
   echo "⚠️ argcomplete not found in venv. Something went wrong."
fi

echo "🎉 Ready to research!"
