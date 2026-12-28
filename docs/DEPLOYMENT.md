# Deployment

The site runs on the **same EC2 server as AutoShield** (t4g.small, ARM, 2 GB memory, Mumbai), next to it
and separate from it: its own folder, containers, database, domain, certificate and deploy key.

```
Internet ──► Nginx on the server :80/:443 ─┬─ AutoShield's domain, bare IP ──► AutoShield (8000, 8080)
                                           └─ this site's domain ─┬─ /api/ ──────► app 127.0.0.1:8001 ──► db (internal)
                                                                  └─ the pages ──► web 127.0.0.1:8081
```

| | |
|---|---|
| Folder on the server | `/opt/multi-agent-research` |
| Settings and keys | `backend/.env` in that folder, never in git |
| Images | `ghcr.io/<owner>/multi-agent-research-app:<commit>` and `...-web:<commit>` |
| Memory limits | app 600 MB, database 300 MB, web 64 MB |

## How a deploy works
```
push to main ─► tests ─► build 2 images (arm64) ─► GHCR ─► ssh "deploy <commit>" ─► deploy.sh ─► check the live site
```

`deploy.sh` accepts only commits that are on `main`. It pulls the images, saves the database, updates it,
replaces the containers, and waits until `/api/health` reports the new commit and the pages load. If that
doesn't happen within 3 minutes, it puts the previous version back and the job turns red.

- **A deploy stops questions that are running.** They are marked as failed and don't count for the user.
- **Changes to the database must only add things** (a table, a column that may be empty). The old version
  still works on the changed database for a moment, and also after going back. To remove a column, first
  deploy a version that doesn't use it.
- `bash deploy/scripts/test_deploy.sh` tests all this with real containers: a first deploy, a database
  change, a version that crashes, a database change that fails, and going back. GitHub runs it too.

## One-time setup
1. **Is there room?** On the server, `free -h` should show at least 600 MB available and `df -h /` at least
   5 GB.
2. **Domain:** on [duckdns.org](https://www.duckdns.org) add a name and set its IP to the server's Elastic IP.
3. **Google sign-in:** in the [Google Cloud console](https://console.cloud.google.com/apis/credentials)
   create an OAuth client of type *Web application*. Under **Authorized JavaScript origins** add
   `https://<name>.duckdns.org`. To try it on your own computer, also add `http://localhost` and
   `http://localhost:5174`. No redirect address is needed.
   Under **Audience** choose *External* and add yourself as a test user. While the app is in testing, only
   people on that list can sign in. **Publish the app** once the site is live: Google asks for the address
   of the homepage and of the privacy page first (**Branding**).
4. **Keys:** make separate keys for the server, each with a low monthly spending limit. Keep Tavily's
   pay-as-you-go off.
5. **Server** (on the server):
   ```bash
   curl -fsSL https://raw.githubusercontent.com/<owner>/multi-agent-research/main/deploy/scripts/setup_server.sh \
     | sudo SITE_HOST=<name>.duckdns.org bash -s -- https://github.com/<owner>/multi-agent-research.git
   nano /opt/multi-agent-research/backend/.env    # fill in what it lists
   ```
   It makes the database password and the session secret itself.
6. **Deploy key** (on your computer, in this repo). It is separate from AutoShield's and can only run
   `deploy.sh`:
   ```bash
   ssh-keygen -t ed25519 -N "" -C multi-agent-research-deploy -f /tmp/mar_key
   ssh -i ~/.ssh/autoshield-key.pem ubuntu@<elastic-ip> \
     "echo 'command=\"/bin/bash /opt/multi-agent-research/deploy/scripts/deploy.sh\",restrict $(cat /tmp/mar_key.pub)' >> ~/.ssh/authorized_keys"
   gh secret set DEPLOY_SSH_KEY < /tmp/mar_key
   ssh-keyscan -t ed25519 <elastic-ip> | gh secret set DEPLOY_KNOWN_HOSTS
   gh variable set DEPLOY_URL --body https://<name>.duckdns.org
   gh variable set DEPLOY_HOST --body <elastic-ip>    # last: this switches the deploy job on
   rm /tmp/mar_key /tmp/mar_key.pub
   ```
7. **First deploy:** Actions → Deploy → **Run workflow**. Then check that AutoShield still works.

## Day to day
On the server, as `ubuntu`, in `/opt/multi-agent-research`, without `sudo` unless shown.

| Task | How |
|---|---|
| Deploy | merge into `main` |
| Go back | `bash deploy/scripts/deploy.sh <older-commit>` |
| Apply a change to `backend/.env` | `bash deploy/scripts/deploy.sh` (also moves to the latest `main`) |
| Apply a change in `deploy/nginx` | `sudo bash deploy/scripts/setup_server.sh` |
| Which version is live? | `curl https://<name>.duckdns.org/api/health` |
| Logs, one JSON object a line | `docker compose -f deploy/docker-compose.yml --env-file backend/.env logs app --tail 100` |
| Stop this site only | `docker compose -f deploy/docker-compose.yml --env-file backend/.env stop` |
| Start it again | the same with `start` |

After a reboot Docker starts everything again by itself.

**Backups:** every deploy saves the database in `backups/` first and keeps the last 7. They are on the same
server, so copy one to your computer now and then. To save one by hand or to put one back:
```bash
compose="docker compose -f deploy/docker-compose.yml --env-file backend/.env"
$compose exec -T db pg_dump -U research -Fc research > backups/by-hand.dump

$compose stop app
$compose exec -T db pg_restore -U research -d research --clean --if-exists < backups/<file>.dump
$compose start app
```
