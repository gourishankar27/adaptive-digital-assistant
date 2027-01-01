# Preview is read-only. Enrollment, scheduling and rotation are separate choices.
[CmdletBinding()]
param(
    [ValidateSet('Preview','Install','Remove')][string]$Action = 'Preview',
    [string]$Folder,
    [string]$Journal,
    [ValidatePattern('^[a-zA-Z_][a-zA-Z_0-9]{0,62}$')][string]$Database,
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$')][string]$Container,
    [string]$CopyTo,
    [switch]$ApproveRetention
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$repo = (Get-Item -LiteralPath (Join-Path $PSScriptRoot '..')).FullName
$python = Join-Path $repo '.venv\Scripts\python.exe'
$scriptFile = Join-Path $PSScriptRoot 'container_backup.py'
$taskName = 'ADA nightly backup ' + [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$description = 'ADA verified nightly backup v1 (owner session only)'
if ($Action -eq 'Remove') {
    $installed = Get-ScheduledTask -TaskPath '\' -TaskName $taskName -ErrorAction Stop
    if ($installed.Description -ne $description -or $installed.Actions.Count -ne 1 -or
        $installed.Actions[0].Execute -ne $python -or $installed.Actions[0].WorkingDirectory -ne $repo) {
        throw 'This task does not belong to this installation.'
    }
    Unregister-ScheduledTask -TaskPath '\' -TaskName $taskName -Confirm:$false
    return
}
if (!$Folder -or !$Journal -or !$Database -or !$Container) { throw 'Supply Folder, Journal, Database and Container.' }
function Format-BackupPath([string]$Path) {
    if ($Path -notmatch '^[a-zA-Z]:[\\/]' -or $Path -match '["\x00-\x1f%]' -or $Path -match '(^|[\\/])\.\.([\\/]|$)') {
        throw 'An absolute local path is required.'
    }
    $item = Get-Item -LiteralPath $Path -Force
    if (!$item.PSIsContainer -or !$item.Parent) { throw 'Use a dedicated existing folder.' }
    $full = $item.FullName.TrimEnd('\','/')
    while ($item) {
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Use a direct folder.' }
        $item = $item.Parent
    }
    return '"' + $full + '"'
}
$arguments = '"' + $scriptFile + '" nightly --folder ' + (Format-BackupPath $Folder) +
    ' --journal ' + (Format-BackupPath $Journal) + ' --database ' + $Database + ' --container ' + $Container
if ($CopyTo) { $arguments += ' --copy-to ' + (Format-BackupPath $CopyTo) }
if ($ApproveRetention) { $arguments += ' --approve-retention' }
if ($Action -eq 'Preview') {
    [pscustomobject]@{Program=$python; Arguments=$arguments; WorkingDirectory=$repo; At='02:30 daily'; Session='Interactive, limited'; Rotation=$ApproveRetention.IsPresent}
    return
}
if (!(Test-Path -LiteralPath $python -PathType Leaf) -or
    !(Test-Path -LiteralPath (Join-Path $Folder 'backup-key.dpapi') -PathType Leaf) -or
    !(Test-Path -LiteralPath (Join-Path $Folder 'ledger-current.adaenc') -PathType Leaf)) {
    throw 'First verify the environment and complete separate recovery enrollment.'
}
& $python $scriptFile dry-run --folder $Folder
if ($LASTEXITCODE) { throw 'Review the protected backup folder first.' }
$who = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
$launch = New-ScheduledTaskAction -Execute $python -Argument $arguments -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Daily -At '02:30'
$options = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName $taskName -TaskPath '\' -Description $description -Principal $principal -Action $launch -Trigger $trigger -Settings $options
