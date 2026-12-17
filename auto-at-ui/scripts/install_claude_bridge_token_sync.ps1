<#
.SYNOPSIS
Keeps the claude-bridge token file in step with the host's Claude Code login (Windows host).

.DESCRIPTION
Registers a scheduled task for the current user that runs
`export_claude_bridge_token.py --sync <TokenDir>` every few minutes with the project's pythonw.exe,
so no window opens. The task runs only while this user is logged on, because it reads this user's
Claude Code credentials. The token never appears in the task, its command line or its log.
See docs/claude-local-bridge.md, section Credentials.

    powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_claude_bridge_token_sync.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_claude_bridge_token_sync.ps1 -Uninstall
#>
param(
    [string]$TokenDir = (Join-Path $HOME ".auto-at\claude-bridge-secrets"),
    [ValidateRange(1, 60)][int]$Minutes = 5,
    [switch]$Uninstall
)
$ErrorActionPreference = "Stop"
$name = "auto-at claude-bridge token sync"

if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $name -Confirm:$false
        Write-Output "removed the task '$name'; the token file is left as it is"
    } else {
        Write-Output "no task '$name'"
    }
    return
}

$root = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $pythonw)) { throw "missing $pythonw; run 'uv sync' in $root first" }
$script = Join-Path $root "scripts\export_claude_bridge_token.py"
$TokenDir = [System.IO.Path]::GetFullPath($TokenDir).TrimEnd("\", "/")

$action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$script`" --sync `"$TokenDir`"" -WorkingDirectory $root
$every = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes $Minutes)
$triggers = @($every)
try {
    $triggers += New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
} catch {
    Write-Output "no logon trigger ($($_.Exception.Message)); the repeating trigger alone is used"
}
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 2)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$task = New-ScheduledTask -Action $action -Trigger $triggers -Settings $settings -Principal $principal `
    -Description "Copies the current Claude Code access token for the local claude-bridge when it changes (auto-at-ui)."
try {
    Register-ScheduledTask -TaskName $name -InputObject $task -Force | Out-Null
} catch {
    if ($triggers.Count -lt 2) { throw }
    Write-Output "registering with the logon trigger failed ($($_.Exception.Message)); retrying without it"
    $task = New-ScheduledTask -Action $action -Trigger @($every) -Settings $settings -Principal $principal `
        -Description "Copies the current Claude Code access token for the local claude-bridge when it changes (auto-at-ui)."
    Register-ScheduledTask -TaskName $name -InputObject $task -Force | Out-Null
}
Start-ScheduledTask -TaskName $name
Write-Output "registered '$name': every $Minutes min; state $TokenDir.sync.json, log $TokenDir.sync.log"

# The first pass tells whether the existing file is managed. A file written before this task existed
# that is not the host's current token is treated as placed by hand and never refreshed.
Start-Sleep -Seconds 5
$status = $null
try { $status = (Get-Content "$TokenDir.sync.json" -Raw | ConvertFrom-Json).status } catch { }
if ($status -eq "manual_token_kept") {
    Write-Output "NOTE: the token file holds a token this script did not write, so the task leaves it alone."
    Write-Output "      If it is an old copy (not a long-lived token from 'claude setup-token'), run once:"
    Write-Output "      uv run python scripts\export_claude_bridge_token.py --force `"$TokenDir`""
} elseif ($status) {
    Write-Output "first pass: $status"
} else {
    Write-Output "first pass not finished yet; see $TokenDir.sync.log"
}
