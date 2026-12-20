$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$HostScript = Join-Path $RootDir "host\local_fonts_host.py"
$InstallDir = Join-Path $env:APPDATA "LocalFontAccessBridge"
$WrapperBat = Join-Path $InstallDir "local_fonts_host.bat"
$ManifestPath = Join-Path $InstallDir "local_font_access_bridge.json"
$RegKey = "HKCU:\Software\Mozilla\NativeMessagingHosts\local_font_access_bridge"

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null

# Locate Python 3 executable (prefer py -3 launcher, fallback to python)
if (Get-Command py -ErrorAction SilentlyContinue) {
    $BatContent = "@echo off`r`npy -3 `"$HostScript`" %*`r`n"
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $BatContent = "@echo off`r`npython `"$HostScript`" %*`r`n"
} else {
    throw "Python 3 was not found in PATH. Please install Python 3 first."
}
Set-Content -Path $WrapperBat -Value $BatContent -Encoding Ascii

$ManifestObj = @{
    name               = "local_font_access_bridge"
    description        = "Local Font Access API Native Messaging Host for Firefox"
    path               = $WrapperBat
    type               = "stdio"
    allowed_extensions = @("local-font-access@leohearts.com")
}
$ManifestObj | ConvertTo-Json -Depth 4 | Set-Content -Path $ManifestPath -Encoding UTF8

New-Item -Path $RegKey -Force | Out-Null
Set-ItemProperty -Path $RegKey -Name "(Default)" -Value $ManifestPath

Write-Host "Installed Native Messaging host manifest: $ManifestPath"
Write-Host "Registered Firefox Native Messaging key:  $RegKey"
