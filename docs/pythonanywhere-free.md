# Deploying to PythonAnywhere Free with GitHub Actions

**Setup guide only.** No workflow is enabled. Start with a manual deployment from `master` after the reviewed rebuild has merged. Once that works, a workflow can deploy subsequent pushes to `master` after the checks pass.

## One-time setup

1. In PythonAnywhere, back up the current WSGI file, Web tab settings and database. Confirm the username and domain. The examples below use the US site and `prince004.pythonanywhere.com`.
2. Create a private folder at `~/web-app-deploy/` with a `releases/` subfolder. Choose a [system image with Python 3.12 or newer](https://help.pythonanywhere.com/pages/PythonVersions/) for Django 6.1. Create a fresh virtual environment outside that folder and select the same Python version and virtual environment in the [Web tab](https://help.pythonanywhere.com/pages/DeployExistingDjangoProject/).
3. Create `~/web-app-deploy/.env` from [the example](../.env.example). The project's settings loader searches parent directories for this shared file. Set a unique production `SECRET_KEY`, the provider keys and the following values. Point `DB_PATH` at the existing production database if you already have one.

   ```dotenv
   DJANGO_ENV=prod
   ALLOWED_HOSTS=prince004.pythonanywhere.com
   DB_PATH=/home/prince004/web-app-deploy/db.sqlite3
   SIMILAR_USE_THREADS=False
   WEBLOCATE_LOCAL_SELF_LOOKUP=False
   ```

   Keep Similar in its bounded sequential mode because [PythonAnywhere web apps do not support threads](https://help.pythonanywhere.com/pages/AsyncInWebApps/). The [free account allowlist](https://www.pythonanywhere.com/whitelist/) currently includes all four provider hosts. Verify both searches on the deployed site.

4. Generate a PythonAnywhere token under **Account → API Token**. In GitHub, create a [production environment](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) restricted to `master`. Add the token as the [environment secret](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets) `PA_API_TOKEN`. Add variables `PA_USERNAME=prince004` and `PA_DOMAIN=prince004.pythonanywhere.com`. Keep the token out of logs and expose it only to the deployment step.

## Plan for each release

1. **Build in GitHub Actions.** Use the host's Python version and Node.js 26 LTS. Install `requirements-dev.txt`, run `npm ci --ignore-scripts`, `npm run build:css`, `python -m pytest` and `ruff check .`. Run `python manage.py collectstatic --noinput` with `DJANGO_ENV=prod`, a temporary random `SECRET_KEY` and the target `ALLOWED_HOSTS`. Include the generated `staticfiles/staticfiles.json` manifest.
2. **Upload to a new directory** under `~/web-app-deploy/releases/<commit-sha>/`. Send only `apps/`, `config/`, `templates/`, `assets/{dist,img,js}/`, `staticfiles/`, `manage.py` and `requirements.txt`. Exclude caches, secrets and databases. Run one deployment at a time and skip the upload if that commit is already active.

   Use the [PythonAnywhere API](https://help.pythonanywhere.com/pages/API/) at `https://www.pythonanywhere.com/api/v0/user/{username}` with the header `Authorization: Token <PA_API_TOKEN>`. For each file, POST a multipart field named `content` to `/files/path/home/{username}/web-app-deploy/releases/{commit-sha}/{relative-path}`. Require HTTP 200 or 201. Allow two seconds between uploads to stay below 40 requests per minute. Retry temporary failures with backoff. Leave the active release unchanged if any upload fails.

3. **Pause before activation for the first deployment and whenever dependencies or migrations change.** In a PythonAnywhere Bash console, activate the site's virtual environment and change to the new release directory. Back up the database before migrations. Run each command only after the preceding one succeeds.

   ```bash
   python -m pip install -r requirements.txt
   python manage.py check --deploy
   python manage.py migrate --noinput
   ```

   The reload API only loads files already on disk. It cannot run these commands.

4. **Activate the verified release.** Save the previous commit ID. Upload the new full commit ID as plain text to `~/web-app-deploy/active-release` using the same file API. On the first deployment, configure the Web tab's WSGI file to read this selector. Let this project's WhiteNoise middleware serve `/static/` by removing any outdated mapping for that URL.

   ```python
   import os
   import re
   import sys
   from pathlib import Path

   root = Path.home() / "web-app-deploy"
   revision = (root / "active-release").read_text().strip()
   if not re.fullmatch(r"[0-9a-f]{40}", revision):
       raise RuntimeError("Invalid release ID")
   sys.path.insert(0, str(root / "releases" / revision))
   os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
   os.environ["DJANGO_ENV"] = "prod"
   from config.wsgi import application
   ```

5. **Reload and verify.** POST to `/webapps/{domain}/reload/` under the same API base. Check `/`, `/weblocate/`, `/similar/` and the linked stylesheet over HTTPS after startup.

## Rollback and upkeep

Restore the previous ID in `active-release` and reload. On the first deployment, restore the original WSGI and Web tab settings instead. A code rollback leaves dependencies and database changes in place, so check compatibility before switching back. Keep the previous working release within the [free plan's 512 MiB disk limit](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/) and renew the web app before its monthly expiry.
