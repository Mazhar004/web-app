"""Audit every locked release, including packages skipped on the current runner."""

import json
import re
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OSV = "https://api.osv.dev/v1/querybatch"


def inventory():
    releases = set()
    for filename in ("requirements.txt", "requirements-dev.txt"):
        before = len(releases)
        for number, line in enumerate((ROOT / filename).read_text().splitlines(), 1):
            pin = line.partition("#")[0].partition(";")[0].strip()
            if not pin or pin == "-r requirements.txt":
                continue
            match = re.fullmatch(r"([\w.-]+)\s*==\s*([\w.+!-]+)", pin)
            if not match:
                raise SystemExit(f"{filename} line {number} requires an exact version pin")
            releases.add(("PyPI", match[1], match[2]))
        if len(releases) == before:
            raise SystemExit(f"No package pins found in {filename}")

    pip = re.search(r"\bpip==([\d.]+)\b", (ROOT / "Dockerfile").read_text())
    if not pip:
        raise SystemExit("Missing pip version in Dockerfile")
    releases.add(("PyPI", "pip", pip[1]))

    packages = json.loads((ROOT / "package-lock.json").read_text())["packages"]
    if not isinstance(packages, dict) or not any(packages):
        raise SystemExit("Missing npm packages in package-lock.json")
    for path, package in packages.items():
        if not path:  # The root project has no registry release.
            continue
        name = package.get("name", path.rpartition("node_modules/")[2])
        version = package["version"]
        if not all(isinstance(value, str) and value.strip() for value in (name, version)):
            raise SystemExit(f"Invalid npm release at {path}")
        releases.add(("npm", name, version))
    return sorted(releases)


def query(queries):
    for attempt in range(4):
        try:
            response = requests.post(
                OSV, json={"queries": queries}, timeout=45, allow_redirects=False
            )
        except (requests.ConnectionError, requests.Timeout):
            if attempt == 3:
                raise
        else:
            if response.status_code == 200:
                body = response.json()
                if not isinstance(body, dict) or body.keys() != {"results"}:
                    raise SystemExit("Malformed OSV response")
                return body["results"]
            if response.status_code not in (408, 429, 500, 502, 503, 504) or attempt == 3:
                raise SystemExit(f"OSV returned HTTP {response.status_code}")
        time.sleep(2 ** (attempt + 1))


def main():
    releases = inventory()
    results = query(
        [
            {"package": {"ecosystem": ecosystem, "name": name}, "version": version}
            for ecosystem, name, version in releases
        ]
    )
    if not isinstance(results, list) or len(results) != len(releases):
        raise SystemExit("Incomplete OSV response")

    matches = []
    for (ecosystem, name, version), result in zip(releases, results, strict=True):
        # OSV returns {} for a clean release. Reject errors and truncated results.
        if not isinstance(result, dict) or result.keys() - {"vulns"}:
            raise SystemExit(f"Unexpected OSV result for {name}")
        vulns = result.get("vulns", [])
        if not isinstance(vulns, list):
            raise SystemExit(f"Malformed OSV result for {name}")
        for vuln in vulns:
            matches.append(f"{ecosystem} {name} {version} — {vuln['id']}")
    if matches:
        raise SystemExit("\n".join(matches))
    print(f"OSV checked {len(releases)} locked releases and found no known vulnerabilities.")


if __name__ == "__main__":
    main()
