<div align="center">

# ✈️ avare-repo

**Your own private chart server for [Avare](https://www.apps4av.org/).**
Mirror the aviation charts and weather data to your own hardware, then point the app at it.

![Docker](https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white)
![nginx](https://img.shields.io/badge/web-nginx-009639?logo=nginx&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

---

## Why?

Avare normally downloads charts from the public apps4av servers. Running your own repository lets you:

- 📥 **Download once, share with every device** on your network
- 🛫 **Prep offline**: charts stay on your server, so updating tablets at the hangar or FBO is fast
- 🌦️ **Keep weather fresh**: weather, TFR, and NEXRAD files refresh automatically
- 🔁 **Stay current hands-free**: new chart cycles are detected, downloaded, and switched on the day they become valid
- 🩺 **Know when something breaks**: built-in Docker health checks, a disk space guard, and optional [Healthchecks.io](https://healthchecks.io) alerts

## How it works

Three containers run together, and all restart automatically unless you stop them:

| Container | Role |
|---|---|
| `avare-web` | Read-only nginx web front end that serves the files (and a browsable directory) |
| `avare-repo` | Checks daily for new chart cycles, downloads new and changed files (using `aria2`), points `version.php` at the cycle that is valid today, and deletes cycles that have expired |
| `avare-wx` | Refreshes weather, TFR, and NEXRAD data every 60 minutes by default, downloading only files that changed |

## Quick start

**Requirements:** Linux host with [Docker](https://docs.docker.com/engine/install/) and Docker Compose, plus enough disk space for the chart data: roughly 15 GB for the `static/` files and 3.5 GB per chart cycle (based on what the server held in December 2026). Two cycles are on disk at once, the current one and the prefetched next one, so plan on about 25 GB plus some spare room (see Disk space).

```bash
# 1. Clone into your Docker projects directory
git clone https://github.com/icarus747/avare-repo.git
cd avare-repo

# 2. Build and start everything
docker compose up -d --build
```

The first run builds the `avare-repo` and `avare-wx` images and then clones Avare's repository to local disk, so **expect it to take a while**. 
You can use `make` to build the images with additional tags. 
Follow progress with:

```bash
docker compose logs -f
```

When it finishes, browse to `http://<your-server>/` to see the file listing.

To update later, pull the new code and **rebuild**. `docker compose up -d` on its own reuses the images you already have, so changes to the scripts don't take effect:

```bash
git pull
docker compose up -d --build
```

## Connect the Avare app

On your phone or tablet:

1. Open **Menu ► Preferences ► Storage and Downloads ► Private Server Address**
2. Enter your server's address followed by `/regions/`:

   ```
   http://<your-server>/regions/
   ```

   Replace `<your-server>` with your server's IP address or hostname, e.g. `http://192.168.1.25/regions/`.

> [!IMPORTANT]
> `/regions/` is required. It mirrors the path layout of the apps4av server.

> [!TIP]
> Give the server a static IP or a DHCP reservation so the address doesn't change. Your phone or tablet must be able to reach the server (same network, or a VPN).

## Configuration

Defaults live in `docker-compose.yml` and the Dockerfiles. `docker-compose.yml` also lists every setting as a commented-out example with its default value, so you can uncomment what you need. Better still, override them with `environment:` in a `docker-compose.override.yml` (it's git-ignored, so your changes survive updates).

| Variable | Service | Default | Purpose |
|---|---|---|---|
| `INTERVAL_MIN` | `wx` | `60` | Minutes between weather / TFR / NEXRAD updates |
| `TZ` | `nginx`, `repo`, `wx` | `America/Chicago` | Timezone for the directory-listing times (`nginx`), the date a new chart cycle becomes valid (`repo`), and log timestamps (`wx`). Set this to your own |
| `REPO` | `repo`, `wx` | `http://www.apps4av.org/regions/` | Upstream source for charts and weather. Set it on both services |
| `CHECK_INTERVAL_HOURS` | `repo` | `24` | Hours between checks for a new chart cycle |
| `RETRY_MINUTES` | `repo` | `30` | Minutes to wait before retrying after a failed check or download |
| `VERSION_POLICY` | `repo` | `valid` | `valid`: `version.php` names the cycle that is valid today. `latest`: the highest number on the server (the old behavior) |
| `PREFETCH_NEXT` | `repo` | `true` | Download the next cycle ahead of time so it is ready the moment it becomes valid. Set to `false` to save disk space |
| `HEALTHCHECKS_URL` | `repo`, `wx` | *(empty)* | Optional [Healthchecks.io](https://healthchecks.io) ping URL (see Health monitoring). Each service needs its own URL. Leave empty to turn pings off |
| `HEALTH_STALL_HOURS` | `repo` | `12` | A single check that runs longer than this makes the container unhealthy |
| `HEALTH_FAIL_HOURS` | `repo` | `3` | Checks that keep failing for longer than this make the container unhealthy |
| `HEALTH_FILE` | `repo`, `wx` | `/tmp/avare-health.json` (`repo`), `/tmp/wx-health.json` (`wx`) | Advanced: where the status file behind the Docker health check is kept. There's normally no reason to change it |
| `MIN_FREE_GB` | `repo` | `10` | Free space (in GB) that must be left over after a download. A download that would eat into it is refused, and the container turns unhealthy if free space drops below it |
| `PRUNE` | `repo` | `true` | Delete chart cycles that have expired (see Keeping charts up to date). Set to `false` to manage old cycles yourself |
| `PRUNE_KEEP_PREVIOUS` | `repo` | `0` | How many expired cycles to keep as a safety net. `1` keeps the most recent expired cycle |
| `PRUNE_DRY_RUN` | `repo` | `false` | Only log what would be deleted, without deleting anything. Handy for a first look |
| `PUID`, `PGID` | `nginx` | `1000` | User and group nginx runs as, so it can read your `config/` folder. These belong to the [linuxserver.io nginx image](https://docs.linuxserver.io/images/docker-nginx/), not to avare-repo |

Example `docker-compose.override.yml` (service names are `nginx`, `repo`, and `wx`):

```yaml
services:
  wx:
    environment:
      - INTERVAL_MIN=30
      - REPO=http://my-buddys-server/regions/
  nginx:
    environment:
      - TZ=America/New_York
  repo:
    environment:
      - TZ=America/New_York
      - REPO=http://my-buddys-server/regions/
```

An override file is also the right place for anything else unique to your setup, such as Traefik labels for a reverse proxy. Docker Compose picks it up automatically.

## Keeping charts up to date

Avare publishes a new chart cycle every 28 days, usually two to three weeks before it takes effect. `avare-repo` handles this for you:

- It checks once a day, and retries after 30 minutes if a check or download fails. To check right away, run `docker compose restart repo`.
- `version.php` always names the cycle that is **valid today**, so the app never downloads data that isn't in effect yet. For example, `2612` is valid from 2026-11-26 until 2026-12-24, and `2613` from 2026-12-24 until 2027-01-21.
- The next cycle is downloaded ahead of time, and `version.php` switches to it just after midnight (container time) on its first valid day.
- Only files that are missing or have changed on the server are downloaded. Files are written as `*.part` and renamed when complete, so the app never sees a half-written file, and an interrupted download resumes where it stopped.

### Automatic cleanup

Once a newer cycle is in place, `avare-repo` deletes the folders of expired cycles (`config/www/regions/xxxx`) so the disk doesn't fill up:

- It runs at the end of every check, and only deletes a folder that is **older than the cycle `version.php` points at**. If a download fails and `version.php` stays on the old cycle, that cycle and everything newer are kept.
- Only folders named like a cycle (`2612`, `2701`, ...) are ever touched. `static/`, `version.php`, the weather zip files, and anything else you keep there are left alone. Symlinked folders are skipped.
- Age is judged by the cycle's date, not its number, so `2701` correctly counts as newer than `2613`.
- Want a look before it deletes anything? Set `PRUNE_DRY_RUN=true`, restart, and read `docker compose logs repo`. Want a safety net? Set `PRUNE_KEEP_PREVIOUS=1`. To manage old cycles yourself, set `PRUNE=false` and delete the older (lower-numbered) folder by hand.

> [!NOTE]
> Nothing inside the data files says when they are valid, so the dates are worked out from the version number: `YY` is the year and `NN` the 28-day [AIRAC](https://www.icao.int/airnavigation/airac) cycle within that year. The year rolls over after the last cycle, so `2613` is followed by `2701`.

> [!IMPORTANT]
> `version.php` is managed by `avare-repo` and reset to the cycle valid today at every check, so editing it by hand won't stick. Set `VERSION_POLICY=latest` if you'd rather it always follow the newest folder on the server.

### Disk space

Before downloading a cycle (or `static/`), `avare-repo` asks the server how big the new and changed files are and checks that they fit with `MIN_FREE_GB` to spare:

- If they don't fit, it first deletes expired cycles (unless `PRUNE=false`) and checks again.
- If there still isn't room, it **skips the download** instead of filling the disk, and logs `NOT ENOUGH DISK SPACE`. What is already downloaded and being served is never touched. The check is repeated every 30 minutes, so freeing some space is all it takes to continue.
- The free space is logged at the start of every check, e.g. `Disk: 62.4 GB free (warning below 10 GB)`.
- A cycle that is prefetched ahead of time is only a best effort. If it doesn't fit, it is skipped with the same message and retried at the next check.

> [!NOTE]
> When a new cycle becomes valid, the cycle it replaces is still being served until the new one is complete, so the disk has to hold both for a while. Space is only freed once `version.php` has switched and the old cycle has expired.

## Health monitoring

All three containers report their health to Docker. Run `docker compose ps` and look for `(healthy)` next to each one, or `docker inspect --format '{{json .State.Health}}' avare-repo` for the last results.

| Container | Healthy while |
|---|---|
| `avare-web` | nginx answers a request on port 80 |
| `avare-repo` | free disk space is at least `MIN_FREE_GB`, no single check has run longer than `HEALTH_STALL_HOURS`, the daily check isn't overdue, and checks haven't been failing for more than `HEALTH_FAIL_HOURS` |
| `avare-wx` | a weather update succeeded within the last three `INTERVAL_MIN` periods (plus 10 minutes) |

The reason for an unhealthy container shows up in `docker inspect` and in the `Output` field above, e.g. `checks have been failing for 3.5 h: not enough disk space for 2613`. A container being unhealthy does not restart it, since restarting wouldn't fix a full disk or an unreachable server; it's there so monitoring tools (Portainer, Uptime Kuma's Docker monitor, `docker ps`) can tell you.

### Alerts with Healthchecks.io

Docker only knows about a problem while the host is up. To get an alert when the whole server is down, or a container stopped reporting, point each service at a [Healthchecks.io](https://healthchecks.io) check (the hosted free tier works, and so does a self-hosted instance):

1. Create one check for `avare-repo`: **Period** 1 day, **Grace time** 12 hours (a big first download can take a while).
2. Create a second check for `avare-wx`: **Period** equal to `INTERVAL_MIN` (1 hour by default), **Grace time** 1 hour.
3. Add each check's ping URL to your `docker-compose.override.yml`, then run `docker compose up -d`:

   ```yaml
   services:
     repo:
       environment:
         - HEALTHCHECKS_URL=https://hc-ping.com/your-repo-uuid
     wx:
       environment:
         - HEALTHCHECKS_URL=https://hc-ping.com/your-wx-uuid
   ```

Each service pings `/start` when a check begins, the plain URL when it succeeds, and `/fail` when it doesn't (with a short reason, such as `not enough disk space for 2613`, as the message). A failed ping never interrupts the downloads. The ping URLs are Healthchecks.io's format; other monitors may not accept them as they are.

## Project layout

```
avare-repo/
├── docker-compose.yml          # Suggested setup: repo, weather updater, nginx
├── Makefile                    # Builds the images (make) and runs the unit tests (make test)
├── .dockerignore               # Keeps config/ (chart data) out of the Docker build context
├── config/
│   ├── nginx/site-confs/
│   │   └── default.conf        # nginx site config (read-only file server)
│   └── www/                    # Web root served by nginx (created on first run)
│       └── regions/            # Everything the Avare app downloads
│           ├── version.php     # Current chart version (just the number)
│           ├── static/         # Static data zips
│           ├── xxxx/           # One folder per chart version (lower number = older)
│           └── *.zip           # Weather / TFR / NEXRAD files, refreshed by avare-wx
├── repo/                       # avare-repo image
│   ├── Dockerfile              # python:3.14-slim + aria2, with a health check
│   └── app/
│       ├── version_checker.py  # Checks for new chart cycles, syncs changed files, sets version.php
│       ├── airac.py            # AIRAC cycle math: which version is valid on a given date
│       ├── housekeeping.py     # Which expired cycles can be deleted, free disk space maths
│       ├── health.py           # Health status file, Docker HEALTHCHECK, Healthchecks.io pings
│       └── requirements.txt    # Python libraries installed at build time
├── weather/                    # avare-wx image
│   ├── Dockerfile              # python:3.14-slim, with a health check
│   └── app/
│       ├── check_weather.py    # Periodic weather / TFR / NEXRAD updates
│       └── requirements.txt    # Python libraries installed at build time
└── tests/
    ├── test_airac.py           # Unit tests for the cycle math (make test)
    ├── test_housekeeping.py    # Unit tests for the cleanup and disk space logic
    ├── test_health.py          # Unit tests for the health checks
    └── test_config_docs.py     # Fails if a setting isn't documented in the README and docker-compose.yml
```

## Uninstalling

To uninstall, stop the docker services `docker compose down` and run `make <option>`.  

Options: 
- `make clean` - deletes the docker images.
- `make delete-repo` - deletes the files under ./config/* except the default.conf
- `make clean-all` deletes the docker images and deletes the repo files.

## Troubleshooting

- **Containers not starting:** run `docker compose logs` to see which service is failing.
- **The log doesn't match this README (old messages, settings ignored):** the container is running an old image. Rebuild with `docker compose up -d --build`, or for a stubborn one `docker compose build --no-cache repo wx && docker compose up -d`. Check that the first log line of `avare-repo` mentions the version policy.
- **Container shows `(unhealthy)`:** run `docker inspect --format '{{json .State.Health.Log}}' avare-repo` (or `avare-wx`, `avare-web`) to read the reason, then see Health monitoring for what each container checks.
- **App can't find charts:** confirm the Private Server Address ends in `/regions/`.
- **App says data is outdated or not yet valid:** check that the server's date and `TZ` are right, and that `version.php` names the cycle valid today (see Keeping charts up to date).
- **`version.php` shows an older cycle than expected:** either the newer cycle isn't valid yet, or the current one is still downloading. Check `docker compose logs -f repo`.
- **Log says `databases.zip is stamped …`:** the `databases.zip` in that folder belongs to a different cycle than its folder name. That's a problem on the upstream server, not with your setup.
- **A chart download keeps failing:** watch `docker compose logs -f repo`. Requests time out after 30 seconds and the sync retries every 30 minutes.
- **Edited `default.conf` and nothing changed:** restart nginx with `docker compose restart nginx`.
- **Directory listing times look off:** set `TZ` on the `nginx` service (see Configuration).
- **Weather files look stale:** check `docker compose logs wx`. A failed download keeps the previous file, and the log shows how many files were updated each cycle.
- **Log says `NOT ENOUGH DISK SPACE`:** the download would leave less than `MIN_FREE_GB` free. Free up space on the disk that holds `config/www/regions/`, or lower `MIN_FREE_GB` if you know the disk is big enough. The next check (within 30 minutes) picks up where it left off.
- **Disk filling up:** expired cycles are deleted automatically (check that `PRUNE` isn't `false`, and look for `Deleted expired cycle` in `docker compose logs repo`). Anything else under `config/www/regions/` is yours to clean up.

## Security

This server is meant for your **local network**.

- It serves plain HTTP with no authentication, and the directory listing is open to anyone who can reach it.
- nginx only answers `GET` and `HEAD` requests. Temporary download files (`*.part` and `*.aria2`) return 404, although they can still appear in the directory listing while a download is running.
- Don't port-forward it to the internet. For access away from home, use a VPN such as WireGuard or Tailscale.
- To listen on one address only, change the port mapping in `docker-compose.yml`, for example `192.168.1.25:80:80`.

## ⚠️ Avare-X is not supported

Avare-X removed the private server option. The only workaround is to point their domain at a local reverse proxy through your own DNS server (for example Pi-hole plus Traefik) and have the proxy redirect to your server. It's possible, but it needs extra setup and is outside the scope of this project.

## License

[MIT](LICENSE)

---

<div align="center">
<sub>Not affiliated with or endorsed by apps4av / Avare.</sub>
</div>
