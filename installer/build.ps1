# Builds the Windows release: the app, Shine Up's setup window and the Inno Setup installer that
# carries both. Run from the repository root on Windows (the release workflow does):
#   pwsh installer/build.ps1
# Output: dist/ShineUp-Setup-<version>-x64.exe
#
# Antivirus programs are wary of new, unsigned programs, and especially of PyInstaller's ready-made
# launcher, which malware reuses. So this build:
#   - compiles PyInstaller's launcher from source (a launcher no one else ships),
#   - gives every exe a version resource (maker, product, version),
#   - ships one plain Inno Setup installer (no single-file self-extracting PyInstaller exe),
#   - signs the exes when a code-signing certificate is provided (SIGN_PFX_BASE64 / SIGN_PFX_PASSWORD).
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

# Every tool's output also goes to build.log; on a failure its last lines become a GitHub
# annotation, which shows on the run page without signing in.
$log = Join-Path (Get-Location) "build.log"
Set-Content $log ""
function Invoke-Step([string]$what, [scriptblock]$command) {
  Write-Host "== $what"
  Add-Content $log "== $what"
  & $command 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath $log -Append | Out-Host
  if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" }
}
trap {
  $tail = (Get-Content $log -Tail 40 -ErrorAction SilentlyContinue) -join "%0A"
  Write-Host "::error title=Installer build::$($_.Exception.Message)%0A$tail"
  exit 1
}

# Read without importing updater.py (it needs PySide6, which is not installed yet).
$version = [regex]::Match((Get-Content updater.py -Raw), '(?m)^VERSION = "([^"]+)"').Groups[1].Value
if (-not $version) { throw "VERSION not found in updater.py" }
$numeric = python -c "import sys; sys.path.insert(0, 'installer'); from version_info import numbers; print('.'.join(map(str, numbers('$version'))))"
if ($LASTEXITCODE -ne 0 -or -not $numeric) { throw "Version $version is not in the a.b.c-beta.n form" }
$shown = $version -replace '^([3-9]|[1-5]\d)000\.(\d+)\.0$', '$1.$2'       # 3000.1.0 reads 3.1 (updater.shown_version)
Write-Host "Building Shine Up $version ($numeric), shown as $shown"

# PyInstaller with a launcher compiled here (needs the MSVC build tools the runner has).
Invoke-Step "pip tools" { python -m pip install --upgrade pip wheel setuptools }
Invoke-Step "requirements" { pip install -r requirements.txt }
$env:PYINSTALLER_COMPILE_BOOTLOADER = "1"
& pip install --force-reinstall --no-binary pyinstaller "pyinstaller==6.22.3" 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath $log -Append | Out-Host
if ($LASTEXITCODE -ne 0) {
  # Better a build with the ready-made launcher than no build at all; say so on the run page.
  Write-Host "::warning title=PyInstaller launcher::Could not compile the launcher from source; using the ready-made one"
  Remove-Item Env:PYINSTALLER_COMPILE_BOOTLOADER
  Invoke-Step "pyinstaller (ready-made launcher)" { pip install "pyinstaller==6.22.3" }
}

New-Item -ItemType Directory -Force installer/payload | Out-Null
Invoke-Step "version info" {
  python installer/version_info.py $version installer/payload/app_version.txt "Shine Up" ShineUp.exe
  python installer/version_info.py $version installer/payload/version_info.txt "Shine Up Setup" ShineUpSetup.exe
}

# Shine Up Pro comes from its own private repository, checked out as shineup_pro. The app runs without it, but
# a release must not go out that way (REQUIRE_PRO).
$pro = @()
if (Test-Path shineup_pro/__init__.py) {
  $pro = @("--exclude-module", "shineup_pro.tests")
  Get-ChildItem shineup_pro -Filter *.py | ForEach-Object {
    $pro += @("--hidden-import", $(if ($_.BaseName -eq "__init__") { "shineup_pro" } else { "shineup_pro.$($_.BaseName)" }))
  }
} elseif ($env:REQUIRE_PRO) { throw "shineup_pro is missing: the release needs Shine Up Pro" }
else { Write-Host "::warning title=Shine Up Pro::Building without shineup_pro" }

# Pages of HTML on a slide run in Windows' own web view. PyInstaller misses the small part of Qt that speaks to it, and
# the other one there would bring a whole browser along.
$webview = python -c "import PySide6, pathlib; print(pathlib.Path(PySide6.__file__).parent / 'plugins/webview/qtwebview_webview2.dll')"
if (-not (Test-Path $webview)) { throw "The web view plugin of Qt is missing" }

Invoke-Step "app" {
  pyinstaller --noconfirm --clean --windowed --onedir `
    --name ShineUp --icon assets/ShineUp.ico `
    --version-file installer/payload/app_version.txt `
    --add-data "assets;assets" `
    --add-data "CHANGELOG.md;." `
    --add-data "CHANGELOG.tr.md;." `
    --hidden-import PySide6.QtMultimedia `
    --hidden-import PySide6.QtMultimediaWidgets `
    --hidden-import PySide6.QtPdf `
    --hidden-import PySide6.QtWebView `
    --add-binary "$webview;PySide6/plugins/webview" `
    --exclude-module PySide6.QtWebEngineCore `
    --collect-binaries ctranslate2 `
    --additional-hooks-dir installer/hooks `
    --exclude-module sherpa_onnx @pro `
    main.py
}

# The setup window: knows the version and how many files the installer writes (for its progress bar).
Copy-Item assets/brand/icon.png installer/payload/icon.png
$files = (Get-ChildItem dist/ShineUp -Recurse -File).Count
@{ version = $version; files = $files } | ConvertTo-Json | Set-Content -Encoding utf8 installer/payload/payload.json
Invoke-Step "setup window" { pyinstaller --noconfirm --clean --distpath dist --workpath build/setupui installer/setup_front.spec }
if (-not (Test-Path dist/ShineUpSetup/ShineUpSetup.exe)) { throw "Setup window build failed" }

# Optional code signing: a signed installer is what really ends "unknown publisher" and false alarms.
$sign = $null
if ($env:SIGN_PFX_BASE64) {
  $pfx = Join-Path $env:RUNNER_TEMP "sign.pfx"
  [IO.File]::WriteAllBytes($pfx, [Convert]::FromBase64String($env:SIGN_PFX_BASE64))
  $signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin" -Recurse -Filter signtool.exe |
    Where-Object { $_.FullName -match "\\x64\\" } | Sort-Object FullName -Descending | Select-Object -First 1
  $sign = { param($file) & $signtool.FullName sign /fd sha256 /td sha256 /tr http://timestamp.digicert.com /f $pfx /p $env:SIGN_PFX_PASSWORD $file
            if ($LASTEXITCODE -ne 0) { throw "Signing $file failed" } }
  & $sign dist/ShineUp/ShineUp.exe
  & $sign dist/ShineUpSetup/ShineUpSetup.exe
}

$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 7\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
  Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup compiler not found" }
Invoke-Step "installer" { & $iscc "/DAppRelease=$version" "/DAppNumeric=$numeric" "/DAppShown=$shown" "/DSetupUI" installer.iss }
$setup = "dist/ShineUp-Setup-$version-x64.exe"
if (-not (Test-Path $setup)) { throw "$setup was not built" }
if ($sign) { & $sign $setup }
if ($env:GITHUB_ENV) { "APP_RELEASE=$version" >> $env:GITHUB_ENV }
Write-Host "Built $setup"
