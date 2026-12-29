<#
Builds ADA.exe into dist/windows, which Git ignores.
It does not start the app, add it to Windows startup, or change your ADA server.
#>
param([switch]$Test)
$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '../..')
$out = Join-Path $root 'dist/windows'
Push-Location $PSScriptRoot
try {
    dotnet restore Ada.Windows.slnx --locked-mode
    if ($LASTEXITCODE) { throw 'The locked Windows dependencies could not be restored.' }
    if ($Test) {
        dotnet test Ada.Windows.slnx --no-restore
        if ($LASTEXITCODE) { throw 'The tests did not pass.' }
    }
    dotnet publish src/Ada.Desktop/Ada.Desktop.csproj -c Release -o $out --no-restore
    if ($LASTEXITCODE) { throw 'The build did not finish. If ADA is open, quit it from the icon by the clock first.' }
    Write-Host "Ready: $(Join-Path $out 'ADA.exe')"
}
finally { Pop-Location }
