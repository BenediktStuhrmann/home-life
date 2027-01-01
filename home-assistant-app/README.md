# Home Life as a Home Assistant App

Runs Home Life (a household task list) on Home Assistant OS and shows it in the
sidebar. "Apps" were called "add-ons" in older Home Assistant versions.

> **Status: not tested on Home Assistant.** In plain Docker, the image builds and
> runs on amd64, and it builds and loads the app on emulated aarch64. It has not
> been installed through a Supervisor or run on a Home Assistant Yellow. See
> [Unverified](#unverified).

## Install from a Git repository

1. Push this repository to a Git host your Home Assistant can reach without a
   login. `repository.yaml` must stay at the repository root.
2. In Home Assistant, open **Settings → Apps → App store** (older versions:
   **Settings → Add-ons → Add-on Store**).
3. In the three-dot menu, choose **Repositories** and add the repository URL.
4. Open **Home Life** in the store and choose **Install**. The device builds the
   image itself, so it needs internet access to Docker Hub and PyPI.
5. Start the app and turn on **Show in sidebar**.

## Install without a Git host

Copy this folder to the device's local apps share (`/addons/home_life` in older
versions, for example through the Samba or SSH app). Then choose **Check for
updates** in the store's three-dot menu. The app appears under local apps.

## How it works

- **Access:** only through Home Assistant ingress, which handles the login. No
  port is published, and the app rejects every peer except the ingress proxy
  (`172.30.32.2`) and itself.
- **Port:** 8099 by default. To change it, edit `ingress_port` and
  `HOME_LIFE_PORT` in `config.yaml` together. It is a packaging setting, not an
  option in the Home Assistant UI, because Home Assistant reads `ingress_port`
  from the app metadata.
- **Entities:** with MQTT turned on in the **Configuration** tab, Home Assistant discovers
  sensors, a button and a switch for each task and goal by itself. No
  files have to be copied. See [Home Life entities in Home Assistant](../docs/home-assistant-mqtt.md).
- **Data:** SQLite database at `/data/home-life.db`. The Supervisor keeps `/data`
  across restarts and updates and includes it in backups. Uninstalling the app
  can delete it.
- **User:** the process runs as root in the container, because the Supervisor
  provides `/data` owned by root.

## Updating the packaged code

The Supervisor can only use files inside this folder when building, so `app/` is
a generated copy of the main source. Do not edit it. From the repository root:

```
python scripts/sync_home_assistant_app.py
```

For a release, raise `version` in both `config.yaml` and `pyproject.toml`, and
update `CHANGELOG.md`. Home Assistant offers an update only when `version` changes.

## Unverified

The Home Assistant developer documentation could not be opened while this was
written, so these points come from general knowledge. Check them against the
[app configuration docs](https://developers.home-assistant.io/docs/apps/configuration)
before the first install:

- The names and values in `config.yaml`, in particular `backup: cold` and
  `environment`.
- The menu names and the local apps folder path above.
- That the Supervisor accepts a Dockerfile without `build.yaml`, using a standard
  Python image instead of a Home Assistant base image.
- The `io.hass.type="app"` label. Older versions used `addon`.
- That ingress requests arrive from `172.30.32.2`. If the panel shows
  "Client not allowed", `HOME_LIFE_ALLOWED_CLIENTS` in the Dockerfile is wrong.
- The option types in `schema`, the files in `translations/`, and that the Supervisor
  writes the options to `/data/options.json`.
- That the Mosquitto app is reachable as `core-mosquitto`.
- Build time and memory use on a Yellow.
