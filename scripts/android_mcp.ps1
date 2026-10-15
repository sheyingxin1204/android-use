# Keep stdout exclusively for the MCP protocol.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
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
$taskPython = Join-Path $taskAndroidHome 'venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython -PathType Leaf)) {
    [Console]::Error.WriteLine('Android Use dependencies missing; run scripts/install_android.ps1 from the source checkout.')
    exit 1
}
if ([string]::IsNullOrWhiteSpace($env:ANDROID_USE_STATE_DIR)) {
    $env:ANDROID_USE_STATE_DIR = Join-Path $taskAndroidHome 'state'
}
$taskRuntimeConfig = Join-Path $taskAndroidHome 'runtime.json'
if ([string]::IsNullOrWhiteSpace($env:ANDROID_USE_ADB) -and (Test-Path -LiteralPath $taskRuntimeConfig -PathType Leaf)) {
    $taskRuntime = [IO.File]::ReadAllText($taskRuntimeConfig, $taskUtf8) | ConvertFrom-Json
    if ($taskRuntime.adb -and (Test-Path -LiteralPath $taskRuntime.adb -PathType Leaf)) {
        $env:ANDROID_USE_ADB = $taskRuntime.adb
    }
}

function ConvertTo-NativeArgument([string] $Value) {
    # Windows PowerShell's native argument binder loses quotes inside JSON.
    # Quote directly using the Windows C-runtime rules, including trailing slashes.
    $taskEscaped = [regex]::Replace($Value, '(\\*)"', '$1$1\"')
    $taskEscaped = [regex]::Replace($taskEscaped, '(\\+)$', '$1$1')
    return '"' + $taskEscaped + '"'
}

$taskArguments = @((Join-Path $taskRoot 'server\android_use.py')) + @($args)
$taskStart = New-Object System.Diagnostics.ProcessStartInfo
$taskStart.FileName = $taskPython
$taskStart.Arguments = (($taskArguments | ForEach-Object { ConvertTo-NativeArgument $_ }) -join ' ')
$taskStart.UseShellExecute = $false
$taskStart.CreateNoWindow = $true
$taskStart.RedirectStandardInput = $true
$taskStart.RedirectStandardOutput = $true
$taskStart.RedirectStandardError = $true
# Forward raw bytes concurrently. Windows PowerShell does not reliably inherit
# a redirected host stdin handle when starting a hidden process. Flush every
# chunk: CopyToAsync alone buffers small MCP messages until the host sends EOF.
Add-Type -TypeDefinition @'
using System.IO;
using System.Threading.Tasks;
public static class AndroidUseStdioBridge {
    public static async Task Copy(Stream input, Stream output) {
        byte[] buffer = new byte[8192];
        int count;
        while ((count = await input.ReadAsync(buffer, 0, buffer.Length).ConfigureAwait(false)) != 0) {
            await output.WriteAsync(buffer, 0, count).ConfigureAwait(false);
            await output.FlushAsync().ConfigureAwait(false);
        }
    }
}
'@
$taskProcess = [System.Diagnostics.Process]::Start($taskStart)
$taskInputCopy = [AndroidUseStdioBridge]::Copy([Console]::OpenStandardInput(), $taskProcess.StandardInput.BaseStream)
$taskOutputCopy = [AndroidUseStdioBridge]::Copy($taskProcess.StandardOutput.BaseStream, [Console]::OpenStandardOutput())
$taskErrorCopy = [AndroidUseStdioBridge]::Copy($taskProcess.StandardError.BaseStream, [Console]::OpenStandardError())
$taskInputClosed = $false
while (-not $taskProcess.WaitForExit(100)) {
    if (-not $taskInputClosed -and $taskInputCopy.IsCompleted) {
        $null = $taskInputCopy.GetAwaiter().GetResult()
        $taskProcess.StandardInput.Close()
        $taskInputClosed = $true
    }
}
$null = $taskOutputCopy.GetAwaiter().GetResult()
$null = $taskErrorCopy.GetAwaiter().GetResult()
$taskExitCode = $taskProcess.ExitCode
$taskProcess.Dispose()
exit $taskExitCode
