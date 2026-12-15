# MG Smart Suite

Automatischer Installer & Updater für **MG Smart Charging**, **MG Smart Preheat** und das kombinierte **MG Cockpit**-Dashboard.

## Voraussetzungen

1. Die **MG / SAIC iSMART (`mg_saic`)** Integration ist in Home Assistant eingerichtet.
2. **`apexcharts-card`** ist über HACS installiert (für die Verbrauchs- und Frost-Diagramme).

## Konfiguration

* **`mg_prefix`**: Standardmäßig `auto` – erkennt deinen Fahrzeug-Präfix (z. B. `mg_mg4_ev_urban`) automatisch aus Home Assistant. Falls mehrere Fahrzeuge vorhanden sind, trage den gewünschten Präfix hier direkt ein.
* **`language`**: `en` oder `de`.
* **`enable_charging` / `enable_preheat` / `enable_cockpit`**: Wähle aus, welche Module und Dashboards installiert und automatisch aktualisiert werden sollen.
* **`wallbox_switch`**: Optional ein Wallbox-Schalter (z. B. `switch.wallbox_charging`) als Not-Stopp-Fallback.
* **`manage_configuration_yaml`**: Ergänzt automatisch `packages: !include_dir_named packages` sowie die gewünschten YAML-Dashboards in `/config/configuration.yaml` (legt vorher ein Backup in `/config/mg_smart_suite_backups/` an).
* **`auto_reload_ha`**: Lädt Helfer, Templates, Skripte und Automationen nach Änderungen automatisch neu bzw. informiert per Benachrichtigung, falls ein einmaliger Neustart erforderlich ist.

## Erste Installation

1. Add-on installieren und Konfiguration speichern.
2. Add-on starten (**Start on boot** empfohlen, damit auch künftige Auto-Updates sofort greifen).
3. Falls im Protokoll oder als Home-Assistant-Benachrichtigung ein Neustart angefordert wird, Home Assistant **einmal neu starten**.
