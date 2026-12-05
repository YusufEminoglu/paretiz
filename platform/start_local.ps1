[CmdletBinding()]
param(
    [ValidateRange(1024, 65535)]
    [int]$Port = 8765,
    # İsteğe bağlı HTTP Basic kullanıcı dosyası (py -3.13 -m api.access add-user AD). Boşsa yalnız bu makine.
    [string]$KullaniciDosyasi = ""
)

$ErrorActionPreference = 'Stop'
$platformRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($KullaniciDosyasi) {
    if (-not (Test-Path $KullaniciDosyasi)) { throw "Kullanıcı dosyası yok: $KullaniciDosyasi" }
    $env:PARETIZ_AUTH_FILE = (Resolve-Path $KullaniciDosyasi).Path
    Write-Host 'Erişim: HTTP Basic (PARETIZ_AUTH_FILE)'
} else {
    Remove-Item Env:PARETIZ_AUTH_FILE -ErrorAction SilentlyContinue
    Write-Host 'Erişim: yalnız bu makine (127.0.0.1)'
}

Write-Host "PARETIZ: http://127.0.0.1:$Port/   Sağlık: http://127.0.0.1:$Port/api/health"
Write-Host 'Durdurmak icin bu pencerede Ctrl+C kullanin.'

# Sunucu her zaman yalnız loopback'te dinler; BELOW_NORMAL öncelik masaüstü kullanımını bozmaz.
$proc = Start-Process -FilePath 'py' -ArgumentList @('-3.13', '-m', 'uvicorn', 'api.main:app', '--app-dir', $platformRoot, '--host', '127.0.0.1', '--port', $Port) -NoNewWindow -PassThru
try {
    Start-Sleep -Milliseconds 800
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$($proc.Id)" | ForEach-Object { (Get-Process -Id $_.ProcessId).PriorityClass = 'BelowNormal' }
    $proc.PriorityClass = 'BelowNormal'
    $proc.WaitForExit()
} finally {
    if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
}
