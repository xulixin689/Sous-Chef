from pathlib import Path


def main() -> None:
    root_dir = Path(__file__).resolve().parents[1]
    target_paths = [
        root_dir / "data" / "memory" / "profiles" / "default_profile.json",
        root_dir / "data" / "memory" / "users" / "default_long_term.json",
        root_dir / "data" / "sessions" / "default.json",
    ]

    for path in target_paths:
        if path.exists():
            path.unlink()
            print(f"Deleted: {path}")
        else:
            print(f"Not found: {path}")


if __name__ == "__main__":
    main()
