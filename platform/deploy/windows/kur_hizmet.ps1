<#
PARETİZ'i Windows'ta oturum açılmadan çalışan zamanlanmış görev olarak kurar (yönetici PowerShell gerekir).
Desen: R-Yersis deploy/windows/kur_hizmet.ps1. Bu betik sistem ayarı değiştirir; bilinçli olarak çalıştırın.
Güvenlik duvarı kuralı EKLEMEZ: uygulama yalnız 127.0.0.1'de dinler. Ağdan erişim gerekiyorsa TLS ters vekil
(ör. Caddy) önüne konur ve PARETIZ_AUTH_FILE ile HTTP Basic kullanıcı dosyası tanımlanır.

Sürüm klasörü tools/build_release.py çıktısından (yalnız commit edilmiş kod) açılmalıdır.

Kullanım (yönetici):
  powershell -ExecutionPolicy Bypass -File deploy\windows\kur_hizmet.ps1 -Kok C:\PARETIZ\paretiz-2.1.0-<sha> -KullaniciDosyasi C:\PARETIZ\guvenli\kullanicilar.txt
#>
param(
    [Parameter(Mandatory = $true)][string]$Kok,
    [string]$KullaniciDosyasi = "",
    [ValidateRange(1024, 65535)][int]$Port = 8765
)
$ErrorActionPreference = "Stop"
$py = (Get-Command py -ErrorAction Stop).Source
if (-not (Test-Path (Join-Path $Kok "api\main.py"))) { throw "PARETİZ kökü değil: $Kok" }
$envLine = ""
if ($KullaniciDosyasi) {
    if (-not (Test-Path $KullaniciDosyasi)) { throw "Kullanıcı dosyası yok: $KullaniciDosyasi (py -3.13 -m api.access add-user AD)" }
    $envLine = "`$env:PARETIZ_AUTH_FILE='$KullaniciDosyasi';"
}
# BELOW_NORMAL öncelik: masaüstü kullanımını (oyun, sunum) bozmaz.
$komut = "$envLine `$p = Start-Process -FilePath '$py' -ArgumentList '-3.13','-m','uvicorn','api.main:app','--app-dir','$Kok','--host','127.0.0.1','--port','$Port' -PassThru -NoNewWindow; `$p.PriorityClass = 'BelowNormal'; `$p.WaitForExit()"
$eylem = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory $Kok -Argument "-NoProfile -WindowStyle Hidden -Command $komut"
$tetik = New-ScheduledTaskTrigger -AtStartup
$ayar = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 3650)
Register-ScheduledTask -TaskName "PARETIZ Sunucu" -Action $eylem -Trigger $tetik -Settings $ayar -User "SYSTEM" -RunLevel Limited -Force
Write-Host "Kuruldu: 'PARETIZ Sunucu' (açılışta). Sağlık: http://127.0.0.1:$Port/api/health"
