# Shared preflight, before fixture creation or installation. Never enumerate attached targets.
function Assert-AdaEmulatorTarget {
    param([string]$Device, [string]$AdbPath)
    if ($Device -cnotmatch '^emulator-[0-9]+$') { throw 'Specify an emulator serial explicitly.' }
    $state = & $AdbPath -s $Device get-state 2>$null
    if ($LASTEXITCODE -ne 0 -or $state -cne 'device') { throw 'Selected emulator unavailable.' }
    $virtual = & $AdbPath -s $Device shell getprop ro.kernel.qemu
    if ($LASTEXITCODE -ne 0 -or $virtual -cne '1') { throw 'Expected an emulator.' }
    $ready = & $AdbPath -s $Device shell getprop sys.boot_completed
    if ($LASTEXITCODE -ne 0 -or $ready -cne '1') { throw 'Wait for the selected emulator to boot.' }
}

function Stop-AdaEmulatorFixture {
    param([System.Diagnostics.Process]$Process)
    # A Windows venv can launch a second interpreter that owns the listening socket.
    if ($Process) {
        try {
            if (-not $Process.HasExited) {
                $Process.Kill($true)
                if (-not $Process.WaitForExit(10000)) { throw 'Validation server did not exit.' }
            }
        } finally { $Process.Dispose() }
    }
}

function Assert-AdaValidationApks {
    param([string]$Android)
    $sdk = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { Join-Path $env:LOCALAPPDATA 'Android/Sdk' }
    $aapt = Join-Path $sdk 'build-tools/35.0.0/aapt2.exe'
    $expected = @{
        'debug' = 'dev.ada.validation.run33.debug'
        'androidTest/debug' = 'dev.ada.validation.run33.debug.test'
    }
    foreach ($folder in $expected.Keys) {
        $metadata = Join-Path $Android "app/build/outputs/apk/$folder/output-metadata.json"
        $content = Get-Content -LiteralPath $metadata -Raw | ConvertFrom-Json
        if ($content.applicationId -cne $expected[$folder]) { throw 'Validation application ID mismatch.' }
        $name = if ($folder -eq 'debug') { 'app-debug.apk' } else { 'app-debug-androidTest.apk' }
        $apk = Join-Path $Android "app/build/outputs/apk/$folder/$name"
        $badging = & $aapt dump badging $apk 2>$null
        if ($LASTEXITCODE -ne 0 -or !$badging -or
            !($badging[0].StartsWith("package: name='$($expected[$folder])' ", [StringComparison]::Ordinal))) {
            throw 'Validation APK contents do not match the selected package.'
        }
    }
}
