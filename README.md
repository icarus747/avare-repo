<div align="center">

# ✈️ avare-repo

**Your own private chart server for [Avare](https://www.apps4av.org/).**
Mirror the aviation charts and weather data to your own hardware, then point the app at it.

![Docker](https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![nginx](https://img.shields.io/badge/web-nginx-009639?logo=nginx&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

---

## Why?

Avare normally downloads charts from the public apps4av servers. Running your own repository lets you:

- 📥 **Download once, share with every device** on your network
- 🛫 **Prep offline**: charts stay on your server, so updating tablets at the hangar or FBO is fast
- 🌦️ **Keep weather fresh**: weather, TFR, and NEXRAD files refresh automatically
- 🔁 **Stay current hands-free**: new chart cycles are detected and synced on restart

## How it works

Three containers run together:

| Container | Role |
|---|---|
| `nginx` | Web front end that serves the files (and a browsable directory) |
| `avare-repo` | Downloads and syncs the master chart zip files |
| `avare-wx` | Periodically refreshes weather, TFR, and NEXRAD data |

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

> [!NOTE]
> The compose file uses `$PWD` for volume paths. Some systems need an absolute path instead. If you see mount errors, replace `$PWD` with the full path to the cloned directory.

When it finishes, browse to `http://<your-server>/` to see the file listing.

## Connect the Avare app

On your phone or tablet:

1. Open **Menu ► Preferences ► Storage and Downloads ► Private Server Address**
2. Enter your server address **with `/regions` on the end**:

 ```
   http://<your-server>/regions
```

   Replace `<your-server>` with your server's IP address or hostname, e.g. `http://192.168.1.25/regions`.


> [!IMPORTANT]
> `/regions` is required. It mirrors the path layout of the apps4av server.

## Keeping charts up to date

When a new chart cycle is released:

1. Restart the containers:
   ```bash
   docker compose restart
   ```
2. `version_checker.py` looks for new data and syncs it to your server.
3. Delete the superseded folder at `config/www/regions/xxxx`, where `xxxx` is the version number. **The lower number is the older data.**

> [!IMPORTANT]
> You may need to set `version.php` manually to the correct version number based on when you initialized or synced the repo. Occasionally a newer cycle is published while its valid period is still in the future.

## Customizing

Create a `docker-compose.override.yml` for settings unique to your setup. A common use is putting the stack behind a reverse proxy such as Traefik. Docker Compose picks the override file up automatically.

## Project layout

| File | Purpose |
|---|---|
| `version_checker.py` | Creates the environment and checks for new chart versions |
| `check_weather.py` | Periodic updates of weather, TFR, and NEXRAD data |
| `requirements.txt` | Python libraries installed at build time |
| `Dockerfile` | Container image (Python 3.12-slim) |
| `docker-compose.yml` | Suggested setup: repo, weather updater, and nginx front end |
| `default` | Basic nginx site configuration |
| `Makefile` | Builds the `repo` and `weather` images |

## Troubleshooting

- **Containers not starting / mount errors:** replace `$PWD` in `docker-compose.yml` with an absolute path.
- **App can't find charts:** confirm the Private Server Address ends in `/regions`.
- **App says data is outdated or not yet valid:** check `version.php` (see the note above).
- **Disk filling up:** delete old version folders under `config/www/regions/`.

## ⚠️ Avare-X is not supported

Avare-X removed the private server option. The only workaround is to point their domain at a local reverse proxy through your own DNS server (for example Pi-hole plus Traefik) and have the proxy redirect to your server. It's possible, but it needs extra setup and is outside the scope of this project.

## License

[MIT](LICENSE)

---

<div align="center">
<sub>Not affiliated with or endorsed by apps4av / Avare.</sub>
</div>
