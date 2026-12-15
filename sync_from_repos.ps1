$ErrorActionPreference = "Stop"
$SuiteRoot = $PSScriptRoot
$WorkspaceRoot = Split-Path -Parent $SuiteRoot
$BundleRoot = Join-Path $SuiteRoot "mg_smart_suite\bundle"

$ChargingDir = Join-Path $BundleRoot "charging"
$PreheatDir = Join-Path $BundleRoot "preheat"

New-Item -ItemType Directory -Force -Path (Join-Path $ChargingDir "locales"), (Join-Path $PreheatDir "locales") | Out-Null

# Charging files
Copy-Item -Force (Join-Path $WorkspaceRoot "ha-mg-smart-charging\packages\mg_smart_charging.yaml") (Join-Path $ChargingDir "mg_smart_charging.yaml")
Copy-Item -Force (Join-Path $WorkspaceRoot "ha-mg-smart-charging\dashboards\mg_smart_charging_dashboard.yaml") (Join-Path $ChargingDir "mg_smart_charging_dashboard.yaml")
Copy-Item -Force (Join-Path $WorkspaceRoot "ha-mg-smart-charging\locales\*.json") (Join-Path $ChargingDir "locales\")

# Preheat files
Copy-Item -Force (Join-Path $WorkspaceRoot "ha-mg-smart-preheat\packages\mg_smart_preheat.yaml") (Join-Path $PreheatDir "mg_smart_preheat.yaml")
Copy-Item -Force (Join-Path $WorkspaceRoot "ha-mg-smart-preheat\dashboards\mg_smart_preheat_dashboard.yaml") (Join-Path $PreheatDir "mg_smart_preheat_dashboard.yaml")
Copy-Item -Force (Join-Path $WorkspaceRoot "ha-mg-smart-preheat\locales\*.json") (Join-Path $PreheatDir "locales\")

Write-Host "Upstream Charging & Preheat files synced into: $BundleRoot" -ForegroundColor Green
