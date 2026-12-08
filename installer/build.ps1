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

$version = python -c "from updater import VERSION; print(VERSION)"
$numeric = python -c "import sys; sys.path.insert(0, 'installer'); from version_info import numbers; print('.'.join(map(str, numbers('$version'))))"
Write-Host "Building Shine Up $version ($numeric)"

# PyInstaller with a launcher compiled here (needs the MSVC build tools the runner has).
python -m pip install --upgrade pip wheel setuptools
pip install -r requirements.txt
$env:PYINSTALLER_COMPILE_BOOTLOADER = "1"
pip install --force-reinstall --no-binary pyinstaller "pyinstaller==6.22.3"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller with a compiled launcher could not be installed" }

New-Item -ItemType Directory -Force installer/payload | Out-Null
python installer/version_info.py $version installer/payload/app_version.txt "Shine Up" ShineUp.exe
python installer/version_info.py $version installer/payload/version_info.txt "Shine Up Setup" ShineUpSetup.exe

pyinstaller --noconfirm --clean --windowed --onedir `
  --name ShineUp --icon assets/ShineUp.ico `
  --version-file installer/payload/app_version.txt `
  --add-data "assets;assets" `
  --hidden-import PySide6.QtMultimedia `
  --hidden-import PySide6.QtMultimediaWidgets `
  --hidden-import PySide6.QtPdf `
  main.py
if ($LASTEXITCODE -ne 0) { throw "App build failed" }

# The setup window: knows the version and how many files the installer writes (for its progress bar).
Copy-Item assets/brand/icon.png installer/payload/icon.png
$files = (Get-ChildItem dist/ShineUp -Recurse -File).Count
@{ version = $version; files = $files } | ConvertTo-Json | Set-Content -Encoding utf8 installer/payload/payload.json
pyinstaller --noconfirm --clean --distpath dist --workpath build/setupui installer/setup_front.spec
if ($LASTEXITCODE -ne 0 -or -not (Test-Path dist/ShineUpSetup/ShineUpSetup.exe)) { throw "Setup window build failed" }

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
& $iscc "/DAppRelease=$version" "/DAppNumeric=$numeric" "/DSetupUI" installer.iss
if ($LASTEXITCODE -ne 0) { throw "Installer build failed" }
$setup = "dist/ShineUp-Setup-$version-x64.exe"
if (-not (Test-Path $setup)) { throw "$setup was not built" }
if ($sign) { & $sign $setup }
if ($env:GITHUB_ENV) { "APP_RELEASE=$version" >> $env:GITHUB_ENV }
Write-Host "Built $setup"
