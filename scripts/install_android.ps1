[CmdletBinding()]
param(
    [string] $PythonPath,
    [string] $CodexPath,
    [switch] $RebuildUi
)

$ErrorActionPreference = 'Stop'
$taskUtf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::InputEncoding = $taskUtf8
[Console]::OutputEncoding = $taskUtf8
$OutputEncoding = $taskUtf8
$env:PYTHONUTF8 = '1'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskAndroidHome = $env:ANDROID_USE_HOME
if ([string]::IsNullOrWhiteSpace($taskAndroidHome)) {
    $taskAndroidHome = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.local\share\android-use'
}
$taskAndroidHome = [IO.Path]::GetFullPath($taskAndroidHome)

function Find-Python {
    $taskCandidates = @()
    if ($PythonPath) {
        $taskCandidates += @{ Path = $PythonPath; Arguments = @() }
    } else {
        foreach ($taskCommand in @(Get-Command python.exe -All -ErrorAction SilentlyContinue)) {
            if ($taskCommand.Source -notlike '*\Microsoft\WindowsApps\*') {
                $taskCandidates += @{ Path = $taskCommand.Source; Arguments = @() }
            }
        }
        foreach ($taskCommand in @(Get-Command py.exe -All -ErrorAction SilentlyContinue)) {
            $taskCandidates += @{ Path = $taskCommand.Source; Arguments = @('-3') }
        }
    }
    foreach ($taskCandidate in $taskCandidates) {
        try {
            $taskPrefix = $taskCandidate.Arguments
            $taskResult = @(& $taskCandidate.Path @taskPrefix -c 'import sys; assert sys.version_info >= (3, 10); print(sys.executable)' 2>$null)
            if ($LASTEXITCODE -eq 0 -and $taskResult.Count -eq 1 -and (Test-Path -LiteralPath $taskResult[0] -PathType Leaf)) {
                return [string] $taskResult[0]
            }
        } catch {
            if ($PythonPath) { throw "Cannot run Python 3.10+ at '$PythonPath': $($_.Exception.Message)" }
        }
    }
    throw 'Python 3.10+ is required. Install Python and rerun with -PythonPath C:\path\to\python.exe.'
}

function Find-Codex {
    $taskCandidates = @()
    if ($CodexPath) {
        $taskCandidates += $CodexPath
    } else {
        $taskCandidates += @(Get-Command codex.exe -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
        $taskAppBin = Join-Path $env:LOCALAPPDATA 'OpenAI\Codex\bin'
        if (Test-Path -LiteralPath $taskAppBin -PathType Container) {
            $taskCandidates += @(Get-ChildItem -LiteralPath $taskAppBin -Filter codex.exe -File -Recurse |
                Sort-Object LastWriteTimeUtc -Descending | ForEach-Object { $_.FullName })
        }
    }
    foreach ($taskCandidate in @($taskCandidates | Select-Object -Unique)) {
        if ([IO.Path]::GetExtension($taskCandidate) -ne '.exe' -or -not (Test-Path -LiteralPath $taskCandidate -PathType Leaf)) {
            continue
        }
        try {
            $taskHelp = @(& $taskCandidate plugin --help 2>$null)
            if ($LASTEXITCODE -eq 0 -and ($taskHelp -join "`n") -match 'marketplace') {
                return [IO.Path]::GetFullPath($taskCandidate)
            }
        } catch {
            if ($CodexPath) { throw "Cannot run Codex plugin CLI at '$CodexPath': $($_.Exception.Message)" }
        }
    }
    throw 'A working Codex executable with plugin support is required. Pass -CodexPath C:\path\to\codex.exe; stale npm .cmd/.ps1 shims are not used.'
}

function Find-Adb {
    if ($env:ANDROID_USE_ADB) {
        if (Test-Path -LiteralPath $env:ANDROID_USE_ADB -PathType Leaf) {
            return [IO.Path]::GetFullPath($env:ANDROID_USE_ADB)
        }
        throw 'ANDROID_USE_ADB does not point to an adb.exe file.'
    }
    $taskCandidates = @(Get-Command adb.exe -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    $taskCandidates += Join-Path $taskAndroidHome 'platform-tools\adb.exe'
    foreach ($taskSdk in @($env:ANDROID_SDK_ROOT, $env:ANDROID_HOME, (Join-Path $env:LOCALAPPDATA 'Android\Sdk'))) {
        if ($taskSdk) { $taskCandidates += Join-Path $taskSdk 'platform-tools\adb.exe' }
    }
    foreach ($taskCandidate in $taskCandidates) {
        if (Test-Path -LiteralPath $taskCandidate -PathType Leaf) {
            return [IO.Path]::GetFullPath($taskCandidate)
        }
    }
    throw 'Android Platform Tools are required. Add adb.exe to PATH or set ANDROID_USE_ADB to its full path.'
}

$taskPython = Find-Python
$taskCodex = Find-Codex
$taskAdb = Find-Adb
& $taskAdb version
if ($LASTEXITCODE -ne 0) { throw 'The selected adb.exe could not run.' }

$taskWidget = Join-Path $taskRoot 'assets\phone-screen.html'
$taskUiRoot = Join-Path $taskRoot 'ui'
$taskNeedsBuild = $RebuildUi -or -not (Test-Path -LiteralPath $taskWidget -PathType Leaf)
if (-not $taskNeedsBuild) {
    $taskWidgetTime = (Get-Item -LiteralPath $taskWidget).LastWriteTimeUtc
    $taskInputs = @('package.json', 'package-lock.json', 'build.mjs', 'index.html', 'style.css', 'tsconfig.json') |
        ForEach-Object { Get-Item -LiteralPath (Join-Path $taskUiRoot $_) }
    $taskInputs += @(Get-ChildItem -LiteralPath (Join-Path $taskUiRoot 'src') -Recurse -File)
    $taskNeedsBuild = @($taskInputs | Where-Object { $_.LastWriteTimeUtc -gt $taskWidgetTime }).Count -gt 0
}
if ($taskNeedsBuild) {
    $taskNpm = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $taskNpm) { throw 'Node.js/npm is required to build the screen widget. Install Node.js and rerun the installer.' }
    Push-Location -LiteralPath $taskUiRoot
    try {
        & $taskNpm.Source ci
        if ($LASTEXITCODE -ne 0) { throw 'npm ci failed while installing pinned widget dependencies.' }
        & $taskNpm.Source run build
        if ($LASTEXITCODE -ne 0) { throw 'Screen widget build failed.' }
    } finally {
        Pop-Location
    }
}

[IO.Directory]::CreateDirectory($taskAndroidHome) | Out-Null
$taskVenv = Join-Path $taskAndroidHome 'venv'
$taskVenvPython = Join-Path $taskVenv 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskVenvPython -PathType Leaf)) {
    & $taskPython -m venv $taskVenv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the isolated Android Use Python environment.' }
}
& $taskVenvPython -m pip install -r (Join-Path $taskRoot 'android\requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Android Use dependency installation failed.' }
& $taskVenvPython (Join-Path $taskRoot 'scripts\package_android.py') --platform windows
if ($LASTEXITCODE -ne 0) { throw 'Android Use Windows packaging failed.' }

$taskMarketplace = Join-Path $taskRoot 'dist\android-marketplace-windows'
& $taskCodex plugin marketplace add $taskMarketplace --json
if ($LASTEXITCODE -ne 0) { throw 'Codex could not register the Android Use marketplace.' }
$taskInstallationOutput = @(& $taskCodex plugin add android-use@android-use-local --json)
if ($LASTEXITCODE -ne 0) { throw 'Codex could not install the Android Use plugin.' }
try {
    $taskInstallation = ($taskInstallationOutput -join "`n") | ConvertFrom-Json
} catch {
    throw 'Codex returned an invalid plugin installation result.'
}
if ($taskInstallation.pluginId -ne 'android-use@android-use-local' -or -not $taskInstallation.installedPath) {
    throw 'Codex did not confirm the expected Android Use plugin installation.'
}
$taskInstalledRoot = (Resolve-Path -LiteralPath $taskInstallation.installedPath).Path
$taskStagedRoot = (Resolve-Path -LiteralPath (Join-Path $taskMarketplace 'android-use')).Path
foreach ($taskExpectedFile in @(Get-ChildItem -LiteralPath $taskStagedRoot -Recurse -File -Force)) {
    $taskFile = $taskExpectedFile.FullName.Substring($taskStagedRoot.Length + 1)
    if (-not (Test-Path -LiteralPath (Join-Path $taskInstalledRoot $taskFile) -PathType Leaf)) {
        throw "Installed Android Use file is missing: $taskFile"
    }
    if ((Get-FileHash -LiteralPath (Join-Path $taskInstalledRoot $taskFile) -Algorithm SHA256).Hash -ne
        (Get-FileHash -LiteralPath $taskExpectedFile.FullName -Algorithm SHA256).Hash) {
        throw "Codex installed stale Android Use content: $taskFile. Reinstall the plugin before continuing."
    }
}
$taskInstalledMcp = [IO.File]::ReadAllText((Join-Path $taskInstalledRoot '.mcp.json'), $taskUtf8) | ConvertFrom-Json
if ($taskInstalledMcp.mcpServers.android_use.command -ne 'powershell.exe' -or
    $taskInstalledMcp.mcpServers.android_use.args[-1] -ne '${PLUGIN_ROOT}/scripts/android_mcp.ps1') {
    throw 'Codex installed an Android Use package without the Windows launcher.'
}
$taskRuntimePath = Join-Path $taskAndroidHome 'runtime.json'
$taskRuntime = [pscustomobject] @{ adb = $taskAdb }
if (Test-Path -LiteralPath $taskRuntimePath -PathType Leaf) {
    try {
        $taskPreviousRuntime = [IO.File]::ReadAllText($taskRuntimePath, $taskUtf8) | ConvertFrom-Json
        if ($taskPreviousRuntime -is [pscustomobject]) { $taskRuntime = $taskPreviousRuntime }
    } catch {
        Write-Warning 'Replacing unreadable local runtime configuration.'
    }
}
$taskRuntime | Add-Member -NotePropertyName adb -NotePropertyValue $taskAdb -Force
$taskRuntimeJson = $taskRuntime | ConvertTo-Json -Depth 20
[IO.File]::WriteAllText($taskRuntimePath, $taskRuntimeJson + "`n", $taskUtf8)
[IO.File]::WriteAllText((Join-Path $taskAndroidHome 'installation.json'), ($taskInstallation | ConvertTo-Json -Depth 20) + "`n", $taskUtf8)
Write-Host "Android Use installed at $taskInstalledRoot"
Write-Host 'Restart Codex desktop, then test Android Use in a new chat to load its tools and screen widget.'
