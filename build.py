#!/usr/bin/env python3
"""Build script with automatic version bumping."""

import subprocess
import sys
from pathlib import Path


def run_command(cmd: list[str], description: str) -> None:
    """Run a shell command with error handling."""
    print(f"→ {description}...")
    result = subprocess.run(cmd, cwd=Path(__file__).parent)
    if result.returncode != 0:
        print(f"✗ {description} failed")
        sys.exit(result.returncode)
    print(f"✓ {description} completed")
    print()


def main():
    """Build aia-cli with version bumping."""
    # Parse arguments
    bump_type = "patch"  # default
    skip_bump = False
    
    skip_lint = False
    skip_tests = False

    for arg in sys.argv[1:]:
        if arg in ["major", "minor", "patch"]:
            bump_type = arg
        elif arg == "--no-bump":
            skip_bump = True
        elif arg == "--skip-lint":
            skip_lint = True
        elif arg == "--skip-tests":
            skip_tests = True
        elif arg in ["-h", "--help"]:
            print("Usage: python build.py [major|minor|patch] [--no-bump] [--skip-lint] [--skip-tests]")
            print()
            print("Options:")
            print("  major          Bump major version (X.0.0)")
            print("  minor          Bump minor version (0.X.0)")
            print("  patch          Bump patch version (0.0.X) [default]")
            print("  --no-bump      Skip version bump")
            print("  --skip-lint    Skip linting and formatting checks")
            print("  --skip-tests   Skip running tests")
            sys.exit(0)
    
    print("=" * 60)
    print("AIA-CLI Build Process")
    print("=" * 60)
    print()
    
    # Step 1: Lint and format check
    if not skip_lint:
        run_command(
            ["uv", "tool", "run", "ruff", "check", "src/aia", "tests"],
            "Linting with ruff"
        )
        run_command(
            ["uv", "tool", "run", "black", "src/aia", "tests"],
            "Formatting with black"
        )
    else:
        print("→ Skipping lint and format checks")
        print()

    # Step 2: Run tests
    if not skip_tests:
        run_command(
            ["uv", "run", "python", "-m", "pytest", "tests/", "-v"],
            "Running tests with pytest"
        )
    else:
        print("→ Skipping tests")
        print()

    # Step 3: Bump version (unless skipped)
    if not skip_bump:
        run_command(
            [sys.executable, "bump_version.py", bump_type],
            f"Bumping version ({bump_type})"
        )
    else:
        print("→ Skipping version bump")
        print()
    
    # Step 4: Clean old builds
    dist_dir = Path(__file__).parent / "dist"
    if dist_dir.exists():
        import shutil
        shutil.rmtree(dist_dir)
        print("✓ Removed old dist directory")
        print()
    
    # Try to uninstall previous version (ignore errors)
    print("→ Cleaning previous installation...")
    result = subprocess.run(
        ["uv", "pip", "uninstall", "-y", "aia-cli"],
        cwd=Path(__file__).parent,
        capture_output=True
    )
    if result.returncode == 0:
        print("✓ Uninstalled previous version")
    else:
        print("  (no previous installation found)")
    print()
    
    # Step 5: Build with uv
    run_command(
        ["uv", "build"],
        "Building package with uv"
    )
    
    # Step 6: Display built files
    if dist_dir.exists():
        files = list(dist_dir.glob("*"))
        print("Built files:")
        for file in files:
            print(f"  • {file.name}")
        print()
    
    print("=" * 60)
    print("✓ Build completed successfully!")
    print("=" * 60)
    print()
    print("To install locally:")
    print("  uv pip install dist/*.whl")
    print()
    print("To publish to PyPI:")
    print("  uv publish")


if __name__ == "__main__":
    main()
