#!/usr/bin/env python3
import re
import sys
from pathlib import Path


def get_current_version(pyproject_path: Path) -> str:
    """Extract current version from pyproject.toml."""
    content = pyproject_path.read_text()
    match = re.search(r'^version\s*=\s*"([^"]+)"', content, re.MULTILINE)
    if not match:
        raise ValueError("Version not found in pyproject.toml")
    return match.group(1)


def parse_version(version: str) -> tuple[int, int, int]:
    """Parse semantic version string."""
    parts = version.split(".")
    if len(parts) != 3:
        raise ValueError(f"Invalid version format: {version}")
    return tuple(map(int, parts))


def bump_version(version: str, bump_type: str = "patch") -> str:
    """Bump version based on type (major, minor, patch)."""
    major, minor, patch = parse_version(version)
    
    if bump_type == "major":
        return f"{major + 1}.0.0"
    elif bump_type == "minor":
        return f"{major}.{minor + 1}.0"
    elif bump_type == "patch":
        return f"{major}.{minor}.{patch + 1}"
    else:
        raise ValueError(f"Invalid bump type: {bump_type}")


def update_pyproject(pyproject_path: Path, new_version: str) -> None:
    """Update version in pyproject.toml."""
    content = pyproject_path.read_text()
    updated = re.sub(
        r'^version\s*=\s*"[^"]+"',
        f'version = "{new_version}"',
        content,
        count=1,
        flags=re.MULTILINE
    )
    pyproject_path.write_text(updated)
    print(f"✓ Updated {pyproject_path.name}: version = \"{new_version}\"")


def update_init_py(init_path: Path, new_version: str) -> None:
    """Update __version__ in aia/__init__.py."""
    content = init_path.read_text()
    updated = re.sub(
        r'__version__\s*=\s*"[^"]+"',
        f'__version__ = "{new_version}"',
        content
    )
    init_path.write_text(updated)
    print(f"✓ Updated {init_path.name}: __version__ = \"{new_version}\"")


def main():
    """Main entry point for version bumping."""
    # Parse arguments
    bump_type = sys.argv[1] if len(sys.argv) > 1 else "patch"
    
    if bump_type not in ["major", "minor", "patch"]:
        print(f"Usage: {sys.argv[0]} [major|minor|patch]")
        print(f"Default: patch")
        sys.exit(1)
    
    # Get project root
    root = Path(__file__).parent
    pyproject_path = root / "pyproject.toml"
    init_path = root / "src" / "aia" / "__init__.py"

    # Get current version and bump
    current_version = get_current_version(pyproject_path)
    new_version = bump_version(current_version, bump_type)

    print(f"Bumping version: {current_version} → {new_version} ({bump_type})")
    print()

    # Update files
    update_pyproject(pyproject_path, new_version)
    update_init_py(init_path, new_version)
    
    print()
    print(f"✓ Version bumped successfully to {new_version}")
    print(f"  Run: git add . && git commit -m 'Bump version to {new_version}' && git tag v{new_version}")


if __name__ == "__main__":
    main()
