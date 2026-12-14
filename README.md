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
- 🔁 **Stay current hands-free**: new chart cycles are detected and downloaded automatically

## How it works

Three containers run together, and all restart automatically unless you stop them:

| Container | Role |
|---|---|
| `avare-web` | Read-only nginx web front end that serves the files (and a browsable directory) |
| `avare-repo` | Checks daily for new chart cycles and downloads the zip files (using `aria2`) |
| `avare-wx` | Refreshes weather, TFR, and NEXRAD data every 60 minutes by default, downloading only files that changed |

## Quick start

**Requirements:** Linux host with [Docker](https://docs.docker.com/engine/install/) and Docker Compose, plus enough disk space for the chart data.

```bash
# 1. Clone into your Docker projects directory
git clone https://github.com/icarus747/avare-repo.git
cd avare-repo

# 2. Build and start everything
docker compose up -d --build
```

The first run builds the `avare-repo` and `avare-wx` images and then clones Avare's repository to local disk, so **expect it to take a while**. Follow progress with:

```bash
docker compose logs -f
```

When it finishes, browse to `http://<your-server>/` to see the file listing.

## Connect the Avare app

On your phone or tablet:

1. Open **Menu ► Preferences ► Storage and Downloads ► Private Server Address**
2. Enter your server's address followed by `/regions`:

   ```
   http://<your-server>/regions
   ```

   Replace `<your-server>` with your server's IP address or hostname, e.g. `http://192.168.1.25/regions`.

> [!IMPORTANT]
> `/regions` is required. It mirrors the path layout of the apps4av server.

> [!TIP]
> Give the server a static IP or a DHCP reservation so the address doesn't change. Your phone or tablet must be able to reach the server (same network, or a VPN).

## Configuration

Defaults live in `docker-compose.yml` and the Dockerfiles. Override them with `environment:` in a `docker-compose.override.yml` (it's git-ignored, so your changes survive updates).

| Variable | Service | Default | Purpose |
|---|---|---|---|
| `INTERVAL_MIN` | `wx` | `60` | Minutes between weather / TFR / NEXRAD updates |
| `TZ` | `nginx` | `America/Chicago` | Timezone for the directory-listing times. Set this to your own |
| `REPO` | `repo`, `wx` | `http://www.apps4av.org/regions/` | Upstream source for charts and weather. Set it on both services |
| `CHECK_INTERVAL_HOURS` | `repo` | `24` | Hours between checks for a new chart cycle |
| `RETRY_MINUTES` | `repo` | `30` | Minutes to wait before retrying after a failed check or download |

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
      - REPO=http://my-buddys-server/regions/
```

An override file is also the right place for anything else unique to your setup, such as Traefik labels for a reverse proxy. Docker Compose picks it up automatically.

## Keeping charts up to date

`avare-repo` checks for a new chart cycle once a day and downloads it automatically. If a check or download fails, it retries after 30 minutes and resumes partial downloads. To check right away, run `docker compose restart repo`.

After a new cycle has downloaded, delete the superseded numbered folder at `config/www/regions/xxxx`, where `xxxx` is the version number. **The lower number is the older data.** Leave `static/`, `version.php`, and the weather zip files in place.

> [!IMPORTANT]
> You may need to set `version.php` manually to the correct version number based on when you initialized or synced the repo. Occasionally a newer cycle is published while its valid period is still in the future. The file contains only the version number, so you can set it with `echo <version> > config/www/regions/version.php`.

## Project layout

```
avare-repo/
├── docker-compose.yml          # Suggested setup: repo, weather updater, nginx
├── Makefile                    # Builds the repo and weather images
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
│   ├── Dockerfile              # python:3.14-slim + aria2
│   └── app/
│       ├── version_checker.py  # Creates the environment, checks for and syncs new chart versions
│       └── requirements.txt    # Python libraries installed at build time
└── weather/                    # avare-wx image
    ├── Dockerfile              # python:3.14-slim
    └── app/
        ├── check_weather.py    # Periodic weather / TFR / NEXRAD updates
        └── requirements.txt    # Python libraries installed at build time
```

## Troubleshooting

- **Containers not starting:** run `docker compose logs` to see which service is failing.
- **App can't find charts:** confirm the Private Server Address ends in `/regions`.
- **App says data is outdated or not yet valid:** check `version.php` (see the note above).
- **A chart download keeps failing:** watch `docker compose logs -f repo`. Requests time out after 30 seconds and the sync retries every 30 minutes.
- **Edited `default.conf` and nothing changed:** restart nginx with `docker compose restart nginx`.
- **Directory listing times look off:** set `TZ` on the `nginx` service (see Configuration).
- **Weather files look stale:** check `docker compose logs wx`. A failed download keeps the previous file, and the log shows how many files were updated each cycle.
- **Disk filling up:** delete old version folders under `config/www/regions/`.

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
