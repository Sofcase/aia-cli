#!/bin/bash
# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

set -e

# Parse arguments
LOCAL_WHEEL=""
YES=false
while [[ $# -gt 0 ]]; do
    case "$1" in
        --local)
            LOCAL_WHEEL="$2"
            shift 2
            ;;
        --yes|-y)
            YES=true
            shift
            ;;
        *)
            shift
            ;;
    esac
done

# Colors for output
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Brand colors: primary green #1dff75, amber #ffbb00
BRAND='\033[38;2;29;255;117m'    # #1dff75
AMBER='\033[38;2;255;187;0m'     # #ffbb00
AIA="${BRAND}aia cli${NC}"

# Configuration
INSTALL_DIR="$HOME/.aia"
GITHUB_REPO="bizcodepub/aia-cli"
PYTHON_MIN_VERSION="3.11"

# Print functions
print_info() {
    echo -e "${BRAND}ℹ${NC} $1" >&2
}

print_success() {
    echo -e "${BRAND}✓${NC} $1" >&2
}

print_error() {
    echo -e "${RED}✗${NC} $1" >&2
}

print_warning() {
    echo -e "${YELLOW}⚠${NC} $1" >&2
}

print_header() {
    echo "" >&2
    echo -e "${BRAND}╭────────────────────────────────────────╮${NC}" >&2
    echo -e "${BRAND}│${NC}          ${AIA} Installation          ${BRAND}│${NC}" >&2
    echo -e "${BRAND}│${NC}   An Intelligent AI Agent by Sofcase   ${BRAND}│${NC}" >&2
    echo -e "${BRAND}╰────────────────────────────────────────╯${NC}" >&2
    echo "" >&2
}

# Check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Compare version numbers (portable — uses Python to avoid relying on GNU sort -V)
version_ge() {
    python3 -c "
import sys
from packaging.version import Version
sys.exit(0 if Version('$1') >= Version('$2') else 1)
" 2>/dev/null || python3 -c "
import sys
a = tuple(int(x) for x in '$1'.split('.'))
b = tuple(int(x) for x in '$2'.split('.'))
sys.exit(0 if a >= b else 1)
"
}

# Get latest release wheel URL from GitHub (or return local path)
get_latest_wheel_url() {
    if [ -n "$LOCAL_WHEEL" ]; then
        if [ ! -f "$LOCAL_WHEEL" ]; then
            print_error "Local wheel not found: $LOCAL_WHEEL"
            exit 1
        fi
        echo "$LOCAL_WHEEL"
        return
    fi

    if ! command_exists curl; then
        print_error "curl is required but not installed"
        exit 1
    fi

    local release_url="https://api.github.com/repos/$GITHUB_REPO/releases/latest"
    local wheel_url=$(curl -sL "$release_url" | grep -o '"browser_download_url":[[:space:]]*"[^"]*\.whl"' | head -1 | cut -d'"' -f4)

    if [ -z "$wheel_url" ]; then
        print_error "No wheel file found in latest release"
        print_info "Please ensure a .whl file is attached to the GitHub release"
        exit 1
    fi

    echo "$wheel_url"
}

# Check Python version
check_python() {
    print_info "Checking Python version..."
    
    if ! command_exists python3; then
        print_error "Python 3 is not installed"
        print_info "Install Python 3.11 or later from https://www.python.org/"
        exit 1
    fi
    
    PYTHON_VERSION=$(python3 --version | cut -d' ' -f2)
    
    if ! version_ge "$PYTHON_VERSION" "$PYTHON_MIN_VERSION"; then
        print_error "Python $PYTHON_VERSION found, but $PYTHON_MIN_VERSION or later is required"
        print_info "Please upgrade Python: https://www.python.org/"
        exit 1
    fi
    
    print_success "Python $PYTHON_VERSION found"
}

# Check pip
check_pip() {
    print_info "Checking pip..."
    
    if ! command_exists pip3; then
        print_error "pip3 is not installed"
        print_info "Install pip: python3 -m ensurepip --upgrade"
        exit 1
    fi
    
    print_success "pip found"
}

# Install aia from GitHub release wheel
install_aia() {
    print_info "Installing ${AIA} to $INSTALL_DIR..."
    
    # Remove existing installation if present
    if [ -d "$INSTALL_DIR" ]; then
        local current_version=""
        if [ -x "$INSTALL_DIR/venv/bin/aia" ]; then
            current_version=$("$INSTALL_DIR/venv/bin/aia" --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)
        fi
        if [ -n "$current_version" ]; then
            print_warning "${AIA} v${current_version} is already installed."
        else
            print_warning "An existing installation was found."
        fi
        if [ "$YES" != true ]; then
            echo -en "${AMBER}Update to the latest version?${NC} [y/N] " >&2
            read -r reply </dev/tty
            if [[ ! "$reply" =~ ^[Yy]$ ]]; then
                print_info "Installation cancelled."
                exit 0
            fi
        fi
        rm -rf "$INSTALL_DIR"
    fi
    
    # Create installation directory
    mkdir -p "$INSTALL_DIR"
    
    # Get wheel source
    if [ -n "$LOCAL_WHEEL" ]; then
        print_info "Using local wheel: $LOCAL_WHEEL"
    else
        print_info "Fetching latest release..."
    fi
    local wheel_url=$(get_latest_wheel_url)
    [ -z "$LOCAL_WHEEL" ] && print_info "Downloading wheel from GitHub release..."
    
    # Create virtual environment
    print_info "Creating virtual environment..."
    python3 -m venv "$INSTALL_DIR/venv" || {
        print_error "Failed to create virtual environment"
        exit 1
    }
    
    # Activate virtual environment and install wheel
    print_info "Installing ${AIA}..."
    print_info "Installing dependencies (this may take 2-3 minutes)..."
    (
        . "$INSTALL_DIR/venv/bin/activate"
        pip install --quiet --upgrade pip
        pip install "$wheel_url" || {
            print_error "Failed to install ${AIA} from wheel"
            print_info "Wheel URL: $wheel_url"
            exit 1
        }
    ) || exit 1
}

# Setup shell configuration
setup_shell() {
    print_info "Setting up shell configuration..."
    
    # Determine shell config file from login shell
    case "$SHELL" in
        */zsh)  SHELL_CONFIG="$HOME/.zshrc" ;;
        */bash) SHELL_CONFIG="$HOME/.bashrc" ;;
        *)      SHELL_CONFIG="$HOME/.profile" ;;
    esac
    
    # Check if already configured
    if grep -q "$INSTALL_DIR/venv/bin" "$SHELL_CONFIG" 2>/dev/null; then
        print_success "Shell already configured"
        return
    fi
    
    # Add to PATH
    echo "" >> "$SHELL_CONFIG"
    echo "# aia" >> "$SHELL_CONFIG"
    echo "export PATH=\"$INSTALL_DIR/venv/bin:\$PATH\"" >> "$SHELL_CONFIG"
    
    print_success "Added to $SHELL_CONFIG"
}

# Test installation
test_installation() {
    print_info "Testing installation..."

    # Activate venv and test
    (
        . "$INSTALL_DIR/venv/bin/activate"
        local version
        version=$(aia --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)
        if [ -n "$version" ]; then
            print_success "${AIA} version ${version} installed"
            return 0
        else
            print_error "${AIA} installation failed verification"
            return 1
        fi
    )
}

# Print next steps
print_next_steps() {
    echo "" >&2
    echo -e "${BRAND}╭────────────────────────────────────────╮${NC}" >&2
    echo -e "${BRAND}│${NC}         Installation Complete!         ${BRAND}│${NC}" >&2
    echo -e "${BRAND}╰────────────────────────────────────────╯${NC}" >&2
    echo "" >&2
    echo -e "${BRAND}Next Steps:${NC}" >&2
    echo "" >&2
    echo -e "Run ${BRAND}aia${NC} command to get started." >&2
    echo "" >&2
}

# Main installation flow
main() {
    print_header

    # Pre-installation checks
    check_python
    check_pip
    
    echo "" >&2
    
    # Installation
    install_aia
    setup_shell
    test_installation
    
    # Completion
    print_next_steps
}

# Run installation
main

# Explicitly exit with success code
exit 0
