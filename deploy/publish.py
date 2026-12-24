"""Publish a checked GitHub release to the PythonAnywhere Files and Web Apps APIs."""

import hashlib
import json
import os
import re
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import requests


class Stylesheet(HTMLParser):
    href = None

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "link" and values.get("rel") == "stylesheet":
            href = values.get("href", "")
            if href.startswith("/static/") and not urlsplit(href).netloc:
                self.href = href


def required(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing production setting {name}")
    return value


class PythonAnywhere:
    def __init__(self):
        username = required("PA_USERNAME")
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", username):
            raise SystemExit("Invalid PA_USERNAME")
        self.domain = os.getenv("PA_DOMAIN") or f"{username}.pythonanywhere.com"
        if self.domain not in (
            f"{username}.pythonanywhere.com",
            f"{username}.eu.pythonanywhere.com",
        ):
            raise SystemExit("PA_DOMAIN must be the account's PythonAnywhere Free hostname")
        host = "eu" if ".eu." in self.domain else "www"
        self.api = f"https://{host}.pythonanywhere.com/api/v0/user/{username}"
        self.files = f"/files/path/home/{username}/web-app-deploy/"
        self.webapp = f"/webapps/{self.domain}/"
        self.token = required("PA_API_TOKEN")

    def request(self, method, path, *, data=None, missing_ok=False):
        # Never forward an API token on redirects, to the website, or to logs.
        files = {"content": ("upload", data)} if data is not None else None
        for attempt in range(4):
            try:
                response = requests.request(
                    method,
                    self.api + path,
                    files=files,
                    headers={"Authorization": f"Token {self.token}"},
                    allow_redirects=False,
                    timeout=(10, 90),
                )
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 3:
                    raise RuntimeError("PythonAnywhere API unreachable") from None
            else:
                if missing_ok and response.status_code == 404:
                    return None
                if response.status_code in (200, 201):
                    return response.content
                if response.status_code not in (409, 429, 500, 502, 503, 504) or attempt == 3:
                    raise RuntimeError(
                        f"PythonAnywhere {method} {path} HTTP {response.status_code}"
                    )
            time.sleep(5 * 2**attempt)

    def upload(self, name, data):
        self.request("POST", self.files + name, data=data)

    def activate(self, selector):
        self.upload("active.json", selector)
        self.request("POST", self.webapp + "reload/")
        self.verify(json.loads(selector)["revision"])

    def verify(self, revision):
        origin = f"https://{self.domain}"
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            time.sleep(5)
            try:
                home = requests.get(origin, timeout=12, allow_redirects=False)
                if home.status_code != 200 or home.headers.get("X-App-Revision") != revision:
                    continue
                css = Stylesheet()
                css.feed(home.text)
                if not css.href:
                    continue
                for path in ("/weblocate/", "/similar/", css.href):
                    page = requests.get(origin + path, timeout=12, allow_redirects=False)
                    if page.status_code != 200 or page.headers.get("X-App-Revision") != revision:
                        break
                    if path == css.href and not page.headers.get("Content-Type", "").startswith(
                        "text/css"
                    ):
                        break
                else:
                    print(f"Verified {revision} at {origin}")
                    return
            except requests.RequestException:
                continue
        raise RuntimeError("Release did not pass HTTPS checks")


def publish(archive):
    host = PythonAnywhere()
    revision = required("GITHUB_SHA")
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise SystemExit("Invalid commit ID")
    env = required("PA_APP_ENV")
    if not re.search(r"(?m)^SECRET_KEY=\S+", env):
        raise SystemExit("PA_APP_ENV must contain a production SECRET_KEY")
    config = json.loads(host.request("GET", host.webapp))
    if str(config.get("python_version")) not in ("3.13", "python313", "python3.13"):
        raise SystemExit("Configure this PythonAnywhere site for Python 3.13 before deploying")

    previous = host.request("GET", host.files + "active.json", missing_ok=True)
    old = json.loads(previous) if previous is not None else None
    if previous is not None and (not old or old["slot"] not in ("blue", "green")):
        raise SystemExit("Invalid previous release selector")
    slot = "green" if old and old["slot"] == "blue" else "blue"
    bundle = archive.read_bytes()
    selector = json.dumps(
        dict(
            slot=slot,
            revision=revision,
            sha256=hashlib.sha256(bundle).hexdigest(),
            domain=host.domain,
        )
    ).encode()
    print(f"Staging {revision} in {slot}")
    host.upload(f"{slot}/site.zip", bundle)
    host.upload(f"{slot}/.env", (env + "\n").encode())
    if previous:
        host.upload("previous.json", previous)
    try:
        host.activate(selector)
    except Exception:
        if previous:
            print("Deployment failed. Restoring the previous release.")
            host.activate(previous)
        else:
            print("First deployment failed. No previous managed release exists.")
        raise


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
