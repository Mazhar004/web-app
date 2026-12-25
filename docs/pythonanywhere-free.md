# Automatic deployment to PythonAnywhere Free

The [CI and deployment workflow](../.github/workflows/ci-deploy.yml) checks every pull request and every push to `master`. Only a successful run for a **merged PR at the current tip of master** can publish. A direct push runs the checks and skips deployment. The workflow never creates or merges a PR.

## Before the first merge

### Prepare the PythonAnywhere site

1. Back up the current Web tab settings, WSGI file and database. Confirm the account name and domain. The examples here use the US site `prince004.pythonanywhere.com`.
2. On the [Web tab](https://www.pythonanywhere.com/user/prince004/webapps/), use a **manual configuration** web app on **Python 3.13**. Choose a [system image that supports Python 3.13](https://help.pythonanywhere.com/pages/PythonVersions/) if necessary. Clear any old virtualenv and `/static/` mapping for this app. The release contains its own dependencies and WhiteNoise serves the compiled assets.
3. Reserve a private directory at `~/web-app-deploy/`. The workflow creates missing directories. The loader uses `~/web-app-deploy/db.sqlite3` for every release. To keep existing users or sessions, put a consistent backup of the existing SQLite database there before the first deployment. Otherwise Django initializes a new database. Never map this directory to a public URL.
4. Under **Web → WSGI configuration file**, replace the starter code with the complete contents of [deploy/pythonanywhere_wsgi.py](../deploy/pythonanywhere_wsgi.py). Save it once. The loader needs its first uploaded release before it can serve requests. Schedule the initial cutover accordingly and let Actions perform the first reload. Update the hosted loader manually if this bootstrap file changes in the future.
5. Generate an [API token](https://www.pythonanywhere.com/account/#api_token). It grants access to the hosting account. Keep it separate from the app configuration.

### Configure GitHub

Create a [GitHub environment](https://github.com/Mazhar004/web-app/settings/environments) named **production**. Restrict deployment branches to `master` and leave required reviewers off for unattended releases. Add the following environment secrets and variables. If environment secrets and branch policies are unavailable on your plan, check [GitHub's plan requirements](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) before using production credentials.

| Kind | Name | Value |
| --- | --- | --- |
| Secret | `PA_API_TOKEN` | Raw token from the PythonAnywhere account, without a prefix |
| Secret | `PA_APP_ENV` | Multiline Django configuration, described below |
| Variable | `PA_USERNAME` | PythonAnywhere username, e.g. `prince004` |
| Variable | `PA_DOMAIN` | Optional US hostname, defaults to `prince004.pythonanywhere.com` for this username. For an EU account set `prince004.eu.pythonanywhere.com`. Omit the scheme and trailing slash. |

For **PA_APP_ENV**, start from the following lines. Fill in the keys in GitHub's secret editor. Use a strong, stable production Django key. To generate one locally, run `python -c "import secrets; print(secrets.token_urlsafe(64))"`. Keep the hosting token out of this secret.

Similar requires the OMDb URL and key. You can leave `SIMILAR_TASTE_API_KEY` blank to use [Wikipedia similarity search with OMDb](../README.md#similar-movie--tv-recommendations) on the free plan. If TasteDive is configured but returns HTTP 403, this happens automatically. Wikipedia needs no key or new GitHub secret.

```dotenv
SECRET_KEY=
WEBLOCATE_IP_API_URL=https://api.ipgeolocation.io/v3/ipgeo
WEBLOCATE_IP_API_KEY=
WEBLOCATE_GEOCODE_API_URL=https://api.opencagedata.com/geocode/v1/json
WEBLOCATE_GEOCODE_API_KEY=
SIMILAR_TASTE_API_URL=https://tastedive.com/api/similar
SIMILAR_TASTE_API_KEY=
SIMILAR_OMDB_API_URL=https://www.omdbapi.com/
SIMILAR_OMDB_API_KEY=
```

GitHub makes the two secrets available only to the final upload step in this workflow. The publisher uploads `PA_APP_ENV` separately as the selected release's private `.env`. The token stays with the API client. The WSGI loader enforces production settings, the site hostname, secure cookies, HTTPS, a shared database and sequential lookups for [PythonAnywhere's single worker](https://help.pythonanywhere.com/pages/AsyncInWebApps/).

## What runs on GitHub

- The test matrix runs pytest twice on each of Python 3.12, 3.13, 3.14 and 3.15, with threaded and sequential searches. It checks Django settings, migrations and dependencies. The existing tests mock the provider APIs.
- The security job runs actionlint, Gitleaks on the checked-out source, npm audits, pip-audit, OSV on all locked releases, Ruff, Bandit, JavaScript syntax checks and Django deployment checks.
- The Docker job builds the production image, audits the installed Python packages, runs migrations and requests the home, WebLocate, Similar and admin login pages.
- The packaging step builds Tailwind CSS, collects static files, bundles the app with Linux Python 3.13 dependencies and boots the WSGI loader in a temporary home with an isolated database and temporary credentials.

To block merges on failed checks, require the four **Django tests** checks, **Security, quality and release package** and **Docker production checks** in the branch rules for `master`. The deployment job already depends on their success.

## Release and recovery

After a merge, Actions rebuilds and checks the actual `master` commit. It confirms the associated PR and branch tip, verifies the downloaded artifact and serializes production deployments. The [PythonAnywhere API](https://help.pythonanywhere.com/pages/API/) uploads the ZIP and configuration to the inactive slot (`blue` or `green`), saves the previous selector, switches `active.json` and reloads the web app. This works without SSH, a running console or scheduled tasks.

On startup, the WSGI loader verifies and extracts a changed archive, runs Django migrations and marks the extracted release ready. Actions then requests the home page, WebLocate, Similar and the linked CSS over HTTPS. Each response must show the expected commit in `X-App-Revision`. Verify a real lookup in each app after first setup or key rotation because the free plan's [outbound allowlist](https://www.pythonanywhere.com/whitelist/) can change.

If activation or a health check fails, the publisher attempts to restore and verify the previous managed release. **Database migrations are not reversed.** Use backward-compatible migrations and back up SQLite before schema changes. On a first deployment there is no previous managed release. Restore your original WSGI settings and database backup if needed.

- For manual code rollback, copy `~/web-app-deploy/previous.json` over `active.json` and reload from the Web tab. This also restores that slot's configuration. Rotate any compromised credentials before doing so.
- After correcting configuration, rerun the latest merged commit's workflow. If the three-day artifact has expired, choose **Re-run all jobs** to rebuild it. A newer commit supersedes an older run.
- Check the [Actions logs](https://github.com/Mazhar004/web-app/actions) and the PythonAnywhere Web tab's error log for failures. Check available storage and renew the web app before its monthly expiry. The [free account](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/) includes 512 MiB for all files. Allow room for both release slots and temporary extraction.
