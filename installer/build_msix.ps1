# Packs the built app (dist/ShineUp, from installer/build.ps1) into an MSIX package for the
# Microsoft Store. The Store signs the package itself, so nothing is signed here.
#   pwsh installer/build_msix.ps1
# Output: dist/ShineUp-<version>-x64.msix
#
# The package identity comes from Partner Center (Apps and games > Shine Up > Product identity):
#   MSIX_IDENTITY_NAME      Package/Identity/Name, e.g. 12345BerkayErdem.ShineUp
#   MSIX_PUBLISHER          Package/Identity/Publisher, e.g. CN=1A2B3C4D-...
#   MSIX_PUBLISHER_NAME     Package/Properties/PublisherDisplayName, e.g. Shine Up
# Without them the package gets test values: fine for checking it builds, refused by the Store.
# MSIX_TOOLS may point at a folder with makeappx.exe and makepri.exe (else the Windows SDK's are used).
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$version = [regex]::Match((Get-Content updater.py -Raw), '(?m)^VERSION = "([^"]+)"').Groups[1].Value
if (-not $version) { throw "VERSION not found in updater.py" }
$packageVersion = python -c "import sys; sys.path.insert(0, 'installer'); from version_info import msix_version; print(msix_version('$version'))"
if ($LASTEXITCODE -ne 0 -or -not $packageVersion) { throw "No Store package version for $version" }
if (-not (Test-Path dist/ShineUp/ShineUp.exe)) { throw "Build the app first (installer/build.ps1): dist/ShineUp/ShineUp.exe is missing" }

$identity = if ($env:MSIX_IDENTITY_NAME) { $env:MSIX_IDENTITY_NAME } else { "ShineUp.Test" }
$publisher = if ($env:MSIX_PUBLISHER) { $env:MSIX_PUBLISHER } else { "CN=ShineUpTest" }
$publisherName = if ($env:MSIX_PUBLISHER_NAME) { $env:MSIX_PUBLISHER_NAME } else { "Shine Up" }
if (-not $env:MSIX_IDENTITY_NAME) {
  Write-Host "::warning title=MSIX::No Partner Center identity set; the package uses test values and cannot go to the Store"
}
Write-Host "Packing Shine Up $version as $identity $packageVersion"

function Find-Tool([string]$name) {
  if ($env:MSIX_TOOLS -and (Test-Path (Join-Path $env:MSIX_TOOLS $name))) { return (Join-Path $env:MSIX_TOOLS $name) }
  $found = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin" -Recurse -Filter $name -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match "\\x64\\" } | Sort-Object FullName -Descending | Select-Object -First 1
  if (-not $found) { throw "$name not found: install the Windows SDK or set MSIX_TOOLS" }
  return $found.FullName
}
$makeappx = Find-Tool "makeappx.exe"
$makepri = Find-Tool "makepri.exe"

$work = "build/msix"
$layout = "$work/layout"
if (Test-Path $work) { Remove-Item -Recurse -Force $work }
New-Item -ItemType Directory -Force $layout | Out-Null

# The manifest, with the identity and version filled in (XML-escaped: a publisher may contain "&").
function Escape([string]$text) { [Security.SecurityElement]::Escape($text) }
$manifest = (Get-Content -Raw -Encoding utf8 installer/msix/AppxManifest.xml).
  Replace("{{IDENTITY_NAME}}", (Escape $identity)).
  Replace("{{PUBLISHER}}", (Escape $publisher)).
  Replace("{{PUBLISHER_DISPLAY_NAME}}", (Escape $publisherName)).
  Replace("{{VERSION}}", $packageVersion)
if ($manifest -match "\{\{") { throw "A {{value}} was left in the manifest" }
[IO.File]::WriteAllText((Join-Path (Resolve-Path $layout) "AppxManifest.xml"), $manifest, [Text.UTF8Encoding]::new($false))

# Logos, and resources.pri so Windows can pick each logo's size. Only the logos are indexed:
# folders inside the app named like languages ("de", "tr") must not be read as resource variants.
python installer/msix/make_logos.py "$layout/Assets"
if ($LASTEXITCODE -ne 0) { throw "Drawing the logos failed" }
$pri = "$work/pri"
New-Item -ItemType Directory -Force $pri | Out-Null
Copy-Item -Recurse "$layout/Assets" "$pri/Assets"
Copy-Item "$layout/AppxManifest.xml" "$pri/AppxManifest.xml"
function Invoke-Tool([string]$what, [scriptblock]$command) {
  # The SDK tools print a lot (in UTF-16); keep it in a log and show its end only on a failure.
  $toolLog = "$work/$what.log"
  & $command *> $toolLog
  if ($LASTEXITCODE -ne 0) {
    Get-Content $toolLog -Tail 30 | Out-Host
    throw "$what failed (exit code $LASTEXITCODE)"
  }
}
Invoke-Tool "makepri-config" { & $makepri createconfig /cf "$pri/priconfig.xml" /dq en-US /pv 10.0.0 /o }
# One package, not a bundle: every logo size goes into the one resources.pri.
[xml]$config = Get-Content "$pri/priconfig.xml"
$packaging = $config.SelectSingleNode("//packaging")
if ($packaging) { [void]$packaging.ParentNode.RemoveChild($packaging) }
$config.Save((Join-Path (Resolve-Path $pri) "priconfig.xml"))
Invoke-Tool "makepri" { & $makepri new /pr $pri /cf "$pri/priconfig.xml" /mn "$pri/AppxManifest.xml" /of "$layout/resources.pri" /o }
if (Get-ChildItem "$layout/resources.*.pri" -ErrorAction SilentlyContinue) { throw "makepri split the resources" }

# The app itself, without the update and setup leftovers the regular installer needs.
Copy-Item -Recurse dist/ShineUp "$layout/ShineUp"
Get-ChildItem "$layout/ShineUp" -Recurse -Include *.bak, *.pyc -File | Remove-Item -Force

$package = "dist/ShineUp-$version-x64.msix"
Invoke-Tool "makeappx" { & $makeappx pack /d $layout /p $package /o }
if ($env:GITHUB_ENV) { "APP_MSIX=$package" >> $env:GITHUB_ENV }
Write-Host "Built $package"
