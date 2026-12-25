"""Install this file once in the PythonAnywhere Web tab, using Python 3.13."""

import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path.home() / "web-app-deploy"


def load_release():
    release = json.loads((ROOT / "active.json").read_bytes())
    slot = release["slot"]
    revision = release["revision"]
    digest = release["sha256"]
    if slot not in ("blue", "green") or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Invalid release selector")
    if sys.version_info[:2] != (3, 13):
        raise RuntimeError("Select Python 3.13 in the PythonAnywhere Web tab")

    folder = ROOT / slot
    app = folder / "app"
    ready = app / ".ready"
    if not ready.exists() or ready.read_text() != digest:
        with (folder / "site.zip").open("rb") as bundle:
            if hashlib.file_digest(bundle, "sha256").hexdigest() != digest:
                raise ValueError("Release checksum mismatch")
            with TemporaryDirectory(dir=folder) as staging, ZipFile(bundle) as archive:
                for member in archive.namelist():
                    if Path(member).is_absolute() or ".." in Path(member).parts:
                        raise ValueError("Invalid path in release")
                archive.extractall(staging)
                if app.exists():
                    shutil.rmtree(app)
                Path(staging).rename(app)

    # python-decouple finds the slot's private .env in the parent of app/.
    if not (folder / ".env").is_file():
        raise RuntimeError("Missing production configuration")
    sys.path[:0] = [str(app), str(app / "vendor")]
    os.environ.update(
        DJANGO_SETTINGS_MODULE="config.settings",
        DJANGO_ENV="prod",
        ALLOWED_HOSTS=release["domain"],
        DB_PATH=str(ROOT / "db.sqlite3"),
        SIMILAR_USE_THREADS="False",
        WEBLOCATE_LOCAL_SELF_LOOKUP="False",
        SECURE_COOKIES="True",
        SECURE_SSL_REDIRECT="True",
    )
    from django.core.management import call_command

    from config.wsgi import application

    if not ready.exists():
        call_command("migrate", interactive=False, verbosity=0)
        ready.write_text(digest)
    return application, revision


django_application, revision = load_release()


def application(environ, start_response):
    def with_revision(status, headers, exc_info=None):
        return start_response(status, [*headers, ("X-App-Revision", revision)], exc_info)

    return django_application(environ, with_revision)
