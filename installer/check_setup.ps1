# Installs a freshly built ShineUp-Setup-*.exe the three ways people run it and fails loudly if
# any of them does not end with Shine Up installed. Used by the release workflow before
# publishing, on a clean Windows runner (admin, no permission prompts).
#   pwsh installer/check_setup.ps1 dist/ShineUp-Setup-<version>-x64.exe
param([Parameter(Mandatory = $true)][string]$Setup)
$ErrorActionPreference = "Stop"
$Setup = (Resolve-Path $Setup).Path
$out = Join-Path (Get-Location) "dist/check"
Remove-Item (Join-Path $env:TEMP "ShineUpSetup-trace.txt") -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $out | Out-Null

$script:steps = New-Object System.Collections.Generic.List[string]
function Note($text) { Write-Host $text; $script:steps.Add($text) }
trap {
  # Shown on the run page (annotations need no sign-in): what failed, what passed before it,
  # and the end of the newest setup log.
  $tail = ""
  $trace = Join-Path $env:TEMP "ShineUpSetup-trace.txt"
  if (Test-Path $trace) { $tail += "--- setup window trace%0A" + ((Get-Content $trace -Tail 20) -join "%0A") + "%0A" }
  $logs = @(Get-ChildItem $out, $env:TEMP -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match "^(silent\.log|Setup Log .*\.txt|ShineUp-Setup-\d+\.log)$" } |
            Sort-Object LastWriteTime -Descending | Select-Object -First 2)
  foreach ($log in $logs) { $tail += "--- $($log.Name)%0A" + ((Get-Content $log.FullName -Tail 15) -join "%0A") + "%0A" }
  $running = (Get-Process | Where-Object { $_.Name -match "ShineUp|\.tmp$|is-" } | ForEach-Object { $_.Name }) -join ", "
  $tail += "--- running: $running"
  Write-Host "::error title=Setup check::$($_.Exception.Message)%0A$($script:steps -join '%0A')%0A$tail"
  exit 1
}

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
function Save-Screen($name) {
  try {
    $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bitmap = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    $graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $bitmap.Save((Join-Path $out "$name.png"))
    $graphics.Dispose(); $bitmap.Dispose()
  } catch { Write-Host "No screenshot ($name): $_" }
}

function Stop-Leftovers {
  Get-Process ShineUp, ShineUpSetup -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}

function Wait-Exit($process, $seconds, $what) {
  if (-not $process.WaitForExit($seconds * 1000)) {
    Save-Screen "$what-timeout"
    Stop-Leftovers
    $process | Stop-Process -Force -ErrorAction SilentlyContinue
    throw "$what did not finish within $seconds s"
  }
}

function Assert-Installed($folder, $what) {
  foreach ($file in @("ShineUp.exe", "unins000.exe", "_internal")) {
    if (-not (Test-Path (Join-Path $folder $file))) { throw "${what}: $file missing in $folder" }
  }
  Note "${what}: installed in $folder"
}

function Remove-Install($folder) {
  $uninstaller = Join-Path $folder "unins000.exe"
  if (Test-Path $uninstaller) {
    Start-Process $uninstaller -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait
  }
}

# 1. Silent install, as IT tools and older Shine Up updaters do it: the classic Inno path.
$one = "C:\ShineUpCheck\Silent"
$p = Start-Process $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "`"/DIR=$one`"", "`"/LOG=$out\silent.log`"" -PassThru
$null = $p.Handle  # keeps ExitCode readable after the process ends
Wait-Exit $p 300 "silent install"
if ($p.ExitCode -ne 0) { throw "silent install exit code $($p.ExitCode)" }
Assert-Installed $one "silent install"
Remove-Install $one

# 2. An update started from inside Shine Up: the exact command line updater.py uses. The violet
#    window must open, install on its own and close.
$two = "C:\ShineUpCheck\Update Test"
$p = Start-Process $Setup -ArgumentList "`"/DIR=$two`" /CLOSEAPPLICATIONS /RESTARTAPPLICATIONS" -PassThru
$null = $p.Handle  # keeps ExitCode readable after the process ends
$sawWindow = $false
for ($i = 0; $i -lt 40 -and -not $p.HasExited; $i++) {
  Start-Sleep -Milliseconds 500
  if (Get-Process ShineUpSetup -ErrorAction SilentlyContinue) {
    if (-not $sawWindow) { Start-Sleep -Seconds 2; Save-Screen "update-window" }
    $sawWindow = $true
  }
}
Wait-Exit $p 180 "update install"
if (-not $sawWindow) { throw "update install: the Shine Up setup window never opened" }
Assert-Installed $two "update install"
Start-Sleep -Seconds 3
Stop-Leftovers
Remove-Install $two

# 3. Double-clicking the downloaded file: the welcome page must show (not the classic wizard).
$p = Start-Process $Setup -PassThru
$null = $p.Handle  # keeps ExitCode readable after the process ends
$sawWindow = $false
for ($i = 0; $i -lt 40 -and -not $sawWindow; $i++) {
  Start-Sleep -Milliseconds 500
  $sawWindow = [bool](Get-Process ShineUpSetup -ErrorAction SilentlyContinue)
}
Start-Sleep -Seconds 3
Save-Screen "welcome"
Stop-Leftovers
$p | Stop-Process -Force -ErrorAction SilentlyContinue
if (-not $sawWindow) { throw "double-click: the Shine Up setup window never opened" }
Note "All setup checks passed"
