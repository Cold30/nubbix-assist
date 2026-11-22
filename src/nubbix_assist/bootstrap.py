"""Optional development configuration, loaded explicitly by the CLI bootstrap."""

from pathlib import Path

from dotenv import load_dotenv


def load_local_env() -> None:
    """Load only the src checkout's root .env, preserving exported variables.

    Wheel installations do not search the working directory or parent folders.
    Missing .env files are valid; production can use environment variables only.
    """
    package = Path(__file__).resolve().parent
    root = package.parent.parent
    if package.parent.name == "src" and (root / "pyproject.toml").is_file():
        load_dotenv(dotenv_path=root / ".env", override=False, encoding="utf-8")
