# run-mobile.ps1 — เปิดเว็บให้ทดสอบบนมือถือ + กล้องสแกน QR (ผ่าน HTTPS tunnel)
# วิธีใช้:  เปิด PowerShell ที่โฟลเดอร์โปรเจกต์ แล้วพิมพ์   .\run-mobile.ps1
# หยุด:    กด Ctrl+C  (สคริปต์จะปิด Django + tunnel ให้เอง)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = Join-Path $PSScriptRoot "venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Host "ไม่พบ venv python ที่ $py" -ForegroundColor Red; exit 1 }

# หา cloudflared (PATH ก่อน, ไม่งั้น path มาตรฐานที่ winget ติดตั้ง)
$cf = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cf) { $cf = "C:\Program Files (x86)\cloudflared\cloudflared.exe" }
if (-not (Test-Path $cf)) {
    Write-Host "ไม่พบ cloudflared — ติดตั้งด้วย:  winget install Cloudflare.cloudflared" -ForegroundColor Red
    exit 1
}

$env:PYTHONUTF8   = "1"
$env:ALLOWED_HOSTS = "*"          # dev เท่านั้น (tunnel สุ่ม host)

# เคลียร์ Django/tunnel เก่าที่อาจค้างพอร์ต 8000
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like '*runserver*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

$out = Join-Path $PSScriptRoot "cf.out"
$err = Join-Path $PSScriptRoot "cf.err"
Remove-Item $out, $err -ErrorAction SilentlyContinue

Write-Host "`nกำลังเปิด tunnel..." -ForegroundColor Cyan
$cfProc = Start-Process -FilePath $cf `
    -ArgumentList "tunnel", "--url", "http://localhost:8000" `
    -RedirectStandardOutput $out -RedirectStandardError $err `
    -NoNewWindow -PassThru

# รอ URL จาก log (สูงสุด ~30 วิ)
$url = $null
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    $m = Select-String -Path $out, $err -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($m) { $url = $m.Matches[0].Value; break }
}

if (-not $url) {
    Write-Host "เปิด tunnel ไม่สำเร็จ — ดู cf.err" -ForegroundColor Red
    if ($cfProc) { Stop-Process -Id $cfProc.Id -Force -ErrorAction SilentlyContinue }
    exit 1
}

$env:SITE_URL = $url     # ให้ QR ฝัง URL HTTPS นี้ (จำเป็นต่อการสแกน)

# หา LAN IP (Wi-Fi/LAN จริง — ข้ามการ์ดเสมือน WSL/VirtualBox/loopback)
$lan = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' `
        -and $_.InterfaceAlias -notlike '*WSL*' -and $_.InterfaceAlias -notlike '*VirtualBox*' `
        -and $_.InterfaceAlias -notlike '*Loopback*' } |
    Sort-Object { $_.InterfaceAlias -notlike '*Wi-Fi*' } |
    Select-Object -First 1 -ExpandProperty IPAddress)

Write-Host ""
Write-Host "==================================================" -ForegroundColor Green
Write-Host "  ทดสอบสแกน QR (ต้องใช้ลิงก์ HTTPS นี้):" -ForegroundColor Green
Write-Host "  $url" -ForegroundColor White
if ($lan) {
    Write-Host "--------------------------------------------------" -ForegroundColor Green
    Write-Host "  เปิดหน้าทั่วไปเร็วๆ (Wi-Fi เดียวกัน, กล้องสแกนไม่ได้):" -ForegroundColor DarkGray
    Write-Host "  http://${lan}:8000" -ForegroundColor Gray
}
Write-Host "==================================================" -ForegroundColor Green
Write-Host "  วิธีทดสอบสแกน:" -ForegroundColor Cyan
Write-Host "   1) บน PC เปิดลิงก์ HTTPS -> ล็อกอิน admin/admin1234" -ForegroundColor Gray
Write-Host "      -> เข้าหน้ารถ -> แท็บข้อมูลรถ -> โชว์ 'QR Code' ค้างไว้" -ForegroundColor Gray
Write-Host "   2) บนมือถือเปิดลิงก์ HTTPS เดียวกัน -> ล็อกอิน chang1/test1234" -ForegroundColor Gray
Write-Host "      -> เมนู 'งานของฉัน' -> ปุ่มสแกนมุมขวาล่าง -> กด Allow กล้อง" -ForegroundColor Gray
Write-Host "   3) เล็งกล้องมือถือไปที่ QR บนจอ PC -> เด้งเข้าหน้าบันทึกงาน" -ForegroundColor Gray
Write-Host "  (กล้องทำงานเฉพาะลิงก์ HTTPS เท่านั้น  หยุด: Ctrl+C)" -ForegroundColor DarkGray
Write-Host "==================================================" -ForegroundColor Green
Write-Host ""

try {
    # bind 0.0.0.0 -> รับได้ทั้ง tunnel (loopback) และ LAN IP
    & $py manage.py runserver 0.0.0.0:8000
}
finally {
    if ($cfProc) { Stop-Process -Id $cfProc.Id -Force -ErrorAction SilentlyContinue }
    Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Remove-Item $out, $err -ErrorAction SilentlyContinue
    Write-Host "`nหยุด Django + tunnel แล้ว" -ForegroundColor Yellow
}
