param([string]$Device)
$ErrorActionPreference = 'Stop'
if ($Device -notmatch '^emulator-[0-9]+$') { throw 'This disposable verification script accepts an emulator serial only' }
$adaPriorSerial = $env:ANDROID_SERIAL
$adaPriorTestCredential = $env:ADA_WEB_TEST_TOKEN
$adaAndroid = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$adaRepository = (Resolve-Path (Join-Path $adaAndroid '../..')).Path
$adaPython = Join-Path $adaRepository '.venv/Scripts/python.exe'
$adaSdk = $env:ANDROID_HOME
if (-not $adaSdk) { $adaSdk = Join-Path $env:LOCALAPPDATA 'Android/Sdk' }
$adaAdb = Join-Path $adaSdk 'platform-tools/adb.exe'
. (Join-Path $PSScriptRoot 'validation-emulator.ps1')
Assert-AdaEmulatorTarget -Device $Device -AdbPath $adaAdb
$adaGradle = Join-Path $adaAndroid 'gradlew.bat'
$adaTemporary = Join-Path $adaAndroid '.gradle/agent-emulator-check'
New-Item -ItemType Directory -Force $adaTemporary | Out-Null
$adaRandom = [byte[]]::new(32)
[Security.Cryptography.RandomNumberGenerator]::Fill($adaRandom)
$adaCredential = [Convert]::ToHexString($adaRandom).ToLowerInvariant()
$adaHelper = $null
function Set-AdaPrivateTestCredential {
    param([string]$AdbPath, [string]$SelectedDevice, [string]$Credential)
    & $AdbPath -s $SelectedDevice shell run-as dev.ada.validation.run33.debug mkdir -p files
    if ($LASTEXITCODE -ne 0) { throw 'App-private test directory could not be created' }
    $adaPipeInfo = [Diagnostics.ProcessStartInfo]::new($AdbPath)
    $adaPipeInfo.UseShellExecute = $false
    $adaPipeInfo.CreateNoWindow = $true
    $adaPipeInfo.RedirectStandardInput = $true
    $adaPipeInfo.RedirectStandardOutput = $true
    $adaPipeInfo.RedirectStandardError = $true
    foreach ($adaArgument in @('-s', $SelectedDevice, 'shell', 'run-as', 'dev.ada.validation.run33.debug', 'sh', '-c', '"cat > files/foundation-test-token"')) {
        $adaPipeInfo.ArgumentList.Add($adaArgument)
    }
    $adaPipe = [Diagnostics.Process]::Start($adaPipeInfo)
    $adaPipe.StandardInput.Write($Credential)
    $adaPipe.StandardInput.Close()
    $adaPipe.WaitForExit()
    if ($adaPipe.ExitCode -ne 0) { throw 'App-private test credential could not be provisioned' }
    $adaPipe.Dispose()
}
try {
    $env:ANDROID_SERIAL = $Device
    & $adaGradle -p $adaAndroid "-Pandroid.injected.device.serial=$Device" '-PadaValidationApplicationId=dev.ada.validation.run33' assembleDebug assembleDebugAndroidTest --console=plain
    if ($LASTEXITCODE -ne 0) { throw 'Android build failed' }
    Assert-AdaValidationApks -Android $adaAndroid
    & $adaAdb -s $Device install -r (Join-Path $adaAndroid 'app/build/outputs/apk/debug/app-debug.apk')
    if ($LASTEXITCODE -ne 0) { throw 'App installation failed' }
    $env:ADA_WEB_TEST_TOKEN = $adaCredential
    $adaHelper = Start-Process -FilePath $adaPython -ArgumentList @('scripts/client_test_server.py', '--port', '18764', '--android-chat-fixtures') -WorkingDirectory $adaRepository -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $adaTemporary 'server-stdout.log') -RedirectStandardError (Join-Path $adaTemporary 'server-stderr.log')
    $env:ADA_WEB_TEST_TOKEN = $adaPriorTestCredential
    $adaReady = $false
    for ($adaAttempt = 0; $adaAttempt -lt 40; $adaAttempt++) {
        if ($adaHelper.HasExited) { throw 'Disposable HTTP test server exited before becoming ready' }
        try {
            $adaHealth = Invoke-WebRequest 'http://127.0.0.1:18764/health/live' -TimeoutSec 2
            if ($adaHealth.StatusCode -eq 200) { $adaReady = $true; break }
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $adaReady) { throw 'Disposable HTTP test server did not become ready' }
    Set-AdaPrivateTestCredential -AdbPath $adaAdb -SelectedDevice $Device -Credential $adaCredential
    & $adaGradle -p $adaAndroid "-Pandroid.injected.device.serial=$Device" '-PadaValidationApplicationId=dev.ada.validation.run33' connectedDebugAndroidTest --console=plain '-Pandroid.testInstrumentationRunnerArguments.class=dev.ada.assistant.AgentUiHttpTest'
    if ($LASTEXITCODE -ne 0) { throw 'Owned tool UI HTTP verification failed' }
    # The connected Gradle task uninstalls both APKs after its selected suite.
    & $adaAdb -s $Device install -r (Join-Path $adaAndroid 'app/build/outputs/apk/debug/app-debug.apk')
    if ($LASTEXITCODE -ne 0) { throw 'Staged recovery app installation failed' }
    & $adaAdb -s $Device install -r (Join-Path $adaAndroid 'app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk')
    if ($LASTEXITCODE -ne 0) { throw 'Staged recovery runner installation failed' }
    Set-AdaPrivateTestCredential -AdbPath $adaAdb -SelectedDevice $Device -Credential $adaCredential
    $adaPrepared = & $adaAdb -s $Device shell am instrument -w -e adaAgentRecovery true -e class 'dev.ada.assistant.AgentRecoveryPrepareTest#prepareCommittedApprovalWithoutDelivery' dev.ada.validation.run33.debug.test/androidx.test.runner.AndroidJUnitRunner
    if ($LASTEXITCODE -ne 0 -or ($adaPrepared -join "`n") -notmatch 'OK \(1 test\)') { throw 'Tool approval recovery preparation failed' }
    $adaRun = [regex]::Match(($adaPrepared -join "`n"), 'recoveryAgentRun=([0-9a-fA-F-]{36})')
    $adaApproval = [regex]::Match(($adaPrepared -join "`n"), 'recoveryAgentApproval=([0-9a-fA-F-]{36})')
    if (-not $adaRun.Success -or -not $adaApproval.Success) { throw 'Tool recovery UUID metadata missing' }
    & $adaAdb -s $Device shell am force-stop dev.ada.validation.run33.debug
    if ($LASTEXITCODE -ne 0) { throw 'Tool recovery force-stop failed' }
    $adaRecovered = & $adaAdb -s $Device shell am instrument -w -e adaAgentRecovery true -e expectedAgentRun $adaRun.Groups[1].Value -e expectedAgentApproval $adaApproval.Groups[1].Value -e class 'dev.ada.assistant.AgentRecoveryResumeTest#exactReceiptIsRestoredByGetAfterActualForceStop' dev.ada.validation.run33.debug.test/androidx.test.runner.AndroidJUnitRunner
    if ($LASTEXITCODE -ne 0 -or ($adaRecovered -join "`n") -notmatch 'OK \(1 test\)') { throw 'Tool recovery after actual force-stop failed' }
    Write-Output 'Tool approval force-stop recovery: 2 stages passed; GET restored original owned receipt without another execution.'
    $adaLaunch = & $adaAdb -s $Device shell am start -S -W -n dev.ada.validation.run33.debug/dev.ada.assistant.MainActivity
    if ($LASTEXITCODE -ne 0 -or ($adaLaunch -join "`n") -notmatch '(?m)^Status: ok\s*$') { throw 'Emulator cold launch did not confirm success' }
    Write-Output 'Emulator cold launch: Status ok.'
} finally {
    $adaInstalled = & $adaAdb -s $Device shell pm path dev.ada.validation.run33.debug
    if ($adaInstalled) { & $adaAdb -s $Device shell run-as dev.ada.validation.run33.debug rm -f files/foundation-test-token }
    if ($adaHelper -and -not $adaHelper.HasExited) { Stop-Process -Id $adaHelper.Id }
    $env:ADA_WEB_TEST_TOKEN = $adaPriorTestCredential
    $env:ANDROID_SERIAL = $adaPriorSerial
    $adaCredential = $null
}
