[CmdletBinding(SupportsShouldProcess,ConfirmImpact='High')]
param(
    [ValidateSet('Plan','Install','Remove')][string]$Mode='Plan',
    [Parameter(Mandatory)][string]$Python
)
$ErrorActionPreference='Stop'
$script = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'window.py')).Path
$program=(Resolve-Path -LiteralPath $Python).Path
if ([IO.Path]::GetFileName($program) -notin @('pythonw.exe','python.exe') -or
    $program.StartsWith('\\') -or $script.StartsWith('\\')) { throw 'Choose a local Python 3.12 executable.' }
$legacyText='"'+$script+'"'
$argsText=$legacyText+' --tray --local-tailnet'
$name='ADA Owner Window (validation)'
if ($Mode -eq 'Plan') {
    Write-Output 'Start ADA in the notification area at interactive sign-in with limited privileges. Sign-in and microphone remain manual. No changes made.'
    return
}
$owner=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$existing=Get-ScheduledTask -TaskName $name -TaskPath '\' -ErrorAction SilentlyContinue
if ($Mode -eq 'Install') {
    if($existing){throw 'The task name is already in use.'}
    $trigger=New-ScheduledTaskTrigger -AtLogOn -User $owner
    $principal=New-ScheduledTaskPrincipal -UserId $owner -RunLevel Limited -LogonType Interactive
    $action=New-ScheduledTaskAction -Execute $program -Argument $argsText -WorkingDirectory $PSScriptRoot
    if ($PSCmdlet.ShouldProcess($name,'Create owner window logon task')) {
        Register-ScheduledTask -TaskName $name -TaskPath '\' -Trigger $trigger -Action $action -Principal $principal | Out-Null
    }
} else {
    if (!$existing -or $existing.Principal.UserId -ne $owner -or $existing.Actions.Count -ne 1 -or
        $existing.Actions[0].Execute -ne $program -or $existing.Actions[0].Arguments -notin @($argsText,$legacyText)) {
        throw 'No matching owner window task to remove.'
    }
    if ($PSCmdlet.ShouldProcess($name,'Remove owner window logon task')) {
        Unregister-ScheduledTask -TaskName $name -TaskPath '\' -Confirm:$false
    }
}
