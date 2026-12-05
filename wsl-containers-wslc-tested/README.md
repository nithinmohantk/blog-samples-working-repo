# WSL containers (wslc) as a Docker Desktop replacement, tested

Sample for the article **WSL Containers (wslc) as a Docker Desktop Replacement, Tested: Builds, File I/O, VPN and the Compose Gap** on [dataa.dev](https://www.dataa.dev/2026/10/22/wsl-containers-wslc-docker-desktop-replacement-tested/).

`lab.ps1` builds and runs a .NET 10 image and a Python image with `wslc`, measures file I/O on each kind of storage,
checks networking from inside a container, and tries the commands a Docker user types from habit. When a Docker engine
answers, it runs the same steps with `docker`, so the two can be compared on one machine.

## What is here

| Path | What it is |
| :--- | :--- |
| `lab.ps1` | The lab. Sections: `info`, `build`, `run`, `io`, `net`, `compat`. |
| `apps/dotnet` | .NET 10 minimal API, multi-stage `Containerfile`, non-root. |
| `apps/python` | Standard-library HTTP service on `python:3.14-slim`, non-root. |
| `.devcontainer/devcontainer.json` | A small dev container definition for VS Code. |
| `examples/` | The recorded output of the runs the article uses. |

## What you need

Windows 11 with WSL 3.0 or later (`wsl --update`), which provides `wslc`. The script does not install or update
anything: if `wslc` is missing it says so and stops. Docker Desktop is optional; start it before the run if you want the
comparison.

```powershell
powershell -ExecutionPolicy Bypass -File .\lab.ps1                 # everything
powershell -ExecutionPolicy Bypass -File .\lab.ps1 -Only io        # one section: info, build, run, io, net, compat
powershell -ExecutionPolicy Bypass -File .\lab.ps1 -Only net       # run once more with your VPN connected
powershell -ExecutionPolicy Bypass -File .\lab.ps1 -Cleanup        # remove the lab's containers, images and volumes
```

Each run writes `results-<timestamp>.txt` next to the script. The script changes nothing outside its own containers,
images, volumes and a work folder under `%TEMP%`. `-Cleanup` leaves the base images it pulled (Debian, nginx, .NET,
Python) in place; remove those yourself if you want the space back.

For the dev container, set `"dev.containers.dockerPath": "wslc"` in VS Code, open this folder and choose
"Dev Containers: Reopen in Container". Set it back to `docker` afterwards if other projects need Docker.

## What was verified

One laptop: 12th generation Intel Core i7-1265U (12 logical processors), 32 GB RAM, Windows 11 Pro Insider Preview
(build 26320), WSL 3.0.5.0 with kernel 6.18.58.1, run on 5 December 2026. Docker Desktop (engine 29.9.3) was used for
the comparison runs. The output is in `examples/`:

| File | Run |
| :--- | :--- |
| `run-full.txt` | All sections with `wslc` only (Docker Desktop not running, no VPN). |
| `run-net-vpn.txt` | `-Only net` with NordVPN connected, `wslc` and Docker. |
| `run-io-with-docker.txt` | `-Only io` with both engines running. |
| `run-cleanup.txt` | `-Cleanup`. |

- Builds: .NET 10 image 68.8 s cold and 0.9 s cached (237 MB); Python image 13.2 s cold and 1.0 s cached (120 MB).
- Run: first HTTP 200 from Windows on `localhost` after 2.7 s (.NET) and 2.2 s (Python).
- File I/O, `wslc` alone, 5,000 small files: about 0.35 s to write on the container file system, a named volume or a
  VHD volume; 37 to 41 s on a Windows folder mounted in (list 22 to 23 s, read 31 to 33 s).
- File I/O with both engines running, Windows folder mounted in: `wslc` 43 to 46 s to write, Docker Desktop 50 to 78 s.
  Named volume: `wslc` about 0.3 s, Docker Desktop about 0.14 s.
- Network: DNS and outbound TCP 443 worked with and without the VPN. A published port answered on `localhost`; on the
  laptop's own network address it answered with Docker Desktop and not with `wslc`.
- Not commands in `wslc`: `compose`, `buildx`, `context`, `system df`; `stats --no-stream` is not recognised.
- Dev container: with the Docker path set to `wslc`, VS Code reopened this folder in the container
  (Dev Containers extension 0.486.0). It was opened once and not timed.

## Known flaws in the script and the recorded output

The script is published as it was run, so these are left in:

- The IP address mask also hides version strings: `wslc version` shows `wslc <ip>` and the kernel shows
  `<ip>-microsoft-standard-WSL2`.
- `wsl --version` prints UTF-16, so its output appears with a space between characters.
- Only the last three lines of each step are kept. In `run-full.txt` the first container file system round shows the
  image pull messages in place of its timings.
- In `run-io-with-docker.txt` the two `wslc volume create` steps exit 1 because the volumes already existed from the
  full run; the script then skips the VHD volume, so that run has no VHD figures.
- `run-cleanup.txt` shows Docker images of the two applications being removed. They came from a Docker build that is
  not in these output files; no figures from it are used.

## What was not tested

Antivirus scanning was not turned off or controlled. The check against the laptop's network address was made from the
laptop itself. Not tested: pushing to a registry, GPU access, the WSL container API (`Microsoft.WSL.Containers`), tools
that use the Docker Engine API such as Testcontainers, multi-platform builds, memory use, and the Intune and Defender
for Endpoint controls.
