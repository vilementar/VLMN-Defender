$store = 'HKCU:\Software\SentinelToolkit\StockValues'
if (Test-Path -LiteralPath $store) { exit 0 }
if (Test-Path -LiteralPath 'HKLM:\SOFTWARE\SentinelToolkit') { exit 0 }
if ((& powercfg.exe /list 2>$null | Out-String) -match '31693169-3169-3169-3169-316931693169') { exit 0 }
if (Test-Path -LiteralPath (Join-Path $env:windir '.pow')) { exit 0 }
$uninstallRoots = @(
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
)
foreach ($root in $uninstallRoots) {
    foreach ($entry in @(Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue)) {
        if (([string]$entry.GetValue('DisplayName') -like 'Sentinel Toolkit*') -or ($entry.PSChildName -like '*SENTINEL-TOOLKIT*')) { exit 0 }
    }
}

$values = @(
    @('Control Panel\Cursors', 'PenVisualization'),
    @('SOFTWARE\Microsoft\Input', 'IsInputAppPreloadEnabled')
)

try {
    New-Item -Path $store -Force -ErrorAction Stop | Out-Null
    foreach ($v in $values) {
        $data = 'absent'
        $key = Get-Item -LiteralPath ('HKCU:\' + $v[0]) -ErrorAction SilentlyContinue
        if ($key -and ($key.GetValueNames() -contains $v[1])) {
            if ($key.GetValueKind($v[1]) -eq [Microsoft.Win32.RegistryValueKind]::DWord) {
                $data = ([int]$key.GetValue($v[1])).ToString([Globalization.CultureInfo]::InvariantCulture)
            } else {
                $data = 'other'
            }
        }
        New-ItemProperty -LiteralPath $store -Name ($v[0] + '\' + $v[1]) -Value $data -PropertyType String -Force -ErrorAction Stop | Out-Null
    }
} catch {
    Write-Output ('Stock value capture failed: ' + $_.Exception.Message)
}
