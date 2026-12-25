"""Build a private deployment ZIP from an installed target and public app files."""

import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent


def add_tree(archive, folder, prefix, extensions=None):
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Refusing symlink in release: {path}")
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        name = prefix / path.relative_to(folder)
        # App tests contain offline fixtures and have no role in the deployed app.
        if prefix == Path("apps") and path.name == "tests.py":
            continue
        # Requests needs certifi's public trust store for provider HTTPS calls.
        unexpected_pem = path.suffix == ".pem" and name != Path("vendor/certifi/cacert.pem")
        if (
            path.name.startswith(".env")
            or path.suffix in {".pyc", ".sqlite3", ".key"}
            or unexpected_pem
        ):
            raise ValueError(f"Unexpected file in release: {path}")
        if extensions is None or path.suffix in extensions:
            archive.write(path, name)


def build(vendor, output):
    if not (vendor / "django/__init__.py").is_file():
        raise ValueError("Install the runtime requirements into the vendor directory first.")
    if not (ROOT / "staticfiles/staticfiles.json").is_file():
        raise ValueError("Run collectstatic with production settings first.")
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        add_tree(archive, vendor, Path("vendor"))
        for name in ("apps", "config"):
            add_tree(archive, ROOT / name, Path(name), {".py"})
        add_tree(archive, ROOT / "templates", Path("templates"), {".html"})
        for name in ("assets/dist", "assets/img", "assets/js", "staticfiles"):
            add_tree(archive, ROOT / name, Path(name))
        for name in ("manage.py", "requirements.txt"):
            archive.write(ROOT / name, name)
    print(f"Built {output.name} ({output.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
