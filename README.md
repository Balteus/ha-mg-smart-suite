# HA MG Smart Suite (Home Assistant Add-on)

One-click **Home Assistant OS / Supervised Add-on** to centrally install and automatically keep up-to-date:
- **[MG Smart Charging](https://github.com/Balteus/ha-mg-smart-charging)** (`ha-mg-smart-charging`) – Configurable charge limit (20%–100%), automatic cutoff, AC charging power learning, and daily/monthly consumption analytics.
- **[MG Smart Preheat](https://github.com/Balteus/ha-mg-smart-preheat)** (`ha-mg-smart-preheat`) – Weather-aware frost detection, dynamic departure timer, cabin heating/defrost, and preheat energy tracking.
- **MG Cockpit** – Combined 5-tab mobile-first dashboard (*Cockpit, Charging, Preheat, Driving & Range, Analytics*).

> **Note:** Home Assistant Add-ons require **Home Assistant OS** or **Home Assistant Supervised**. For Home Assistant Container (Docker) or Core, use the standalone deployment scripts in the individual repositories ([ha-mg-smart-charging](https://github.com/Balteus/ha-mg-smart-charging) / [ha-mg-smart-preheat](https://github.com/Balteus/ha-mg-smart-preheat)).

<p align="center">
  <img src="docs/dashboard.png" alt="MG Smart Cockpit Dashboard" width="1000">
</p>

---

## Installation (for Users)

### Prerequisites
1. Working **MG / SAIC iSMART (`mg_saic`)** integration in Home Assistant.
2. **[`apexcharts-card`](https://github.com/RomRider/apexcharts-card)** installed via HACS.

### Add Repository & Install
1. Click the button below (or go to **Settings → Add-ons → Add-on Store → ⋮ → Repositories** and add `https://github.com/Balteus/ha-mg-smart-suite`):

   [![Open your Home Assistant instance and show the add add-on repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FBalteus%2Fha-mg-smart-suite)

2. Install **MG Smart Suite**.
3. Open **Configuration**, leave `mg_prefix: auto` (or enter your prefix), pick your `language` (`en` / `de`) and desired modules (`enable_charging`, `enable_preheat`, `enable_cockpit`), and click **Save**.
4. Click **Start** (and leave **Start on boot** & **Auto update** enabled so future updates apply automatically).
5. On first installation, restart Home Assistant **once** when prompted so `packages` and the new YAML dashboards are loaded.

---

## Maintainer Workflow (How to Publish Updates)

1. Edit `ha-mg-smart-charging`, `ha-mg-smart-preheat`, or `mg_smart_suite/bundle/cockpit/mg_smart_cockpit_view.yaml` directly in this repository and push to GitHub.
2. Sync any updated files from `ha-mg-smart-charging` and `ha-mg-smart-preheat` into `ha-mg-smart-suite`:
   - **Locally:** Run `.\sync_from_repos.ps1`, bump `version:` in `mg_smart_suite/config.yaml` (e.g. `"1.0.1"`), and `git push`.
   - **Or directly on GitHub:** Open **Actions → Sync Upstream Modules → Run workflow** (pulls latest `main` from both repos, bumps the patch version in `config.yaml`, and commits automatically).
3. As soon as `version:` in `mg_smart_suite/config.yaml` increases, every Home Assistant user automatically sees the update in their Add-on Store!
