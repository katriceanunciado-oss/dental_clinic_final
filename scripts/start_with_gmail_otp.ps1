$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
Write-Host '=== Dental Clinic: Gmail OTP Setup ===' -ForegroundColor Cyan
Write-Host 'Start MySQL in XAMPP before continuing.'
Write-Host 'Use a NEW Google App Password. Never paste it in a chat.' -ForegroundColor Yellow
$env:SMTP_HOST='smtp.gmail.com'
$env:SMTP_PORT='587'
while ($true) {
  $env:SMTP_USER=(Read-Host 'Gmail sender address (personal Gmail is OK)').Trim()
  $env:SMTP_FROM=$env:SMTP_USER
  $secure=Read-Host 'NEW Google 16-character App Password (hidden)' -AsSecureString
  $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
  try { $env:SMTP_PASSWORD=([Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) -replace '\s','') }
  finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
  if (-not $env:SMTP_USER -or -not $env:SMTP_PASSWORD) { Write-Host 'Both fields are required.' -ForegroundColor Red; continue }
  python scripts/test_smtp.py
  if ($LASTEXITCODE -eq 0) { break }
  Write-Host 'SMTP login failed. Generate a NEW App Password or use a personal Gmail if school Gmail is restricted.' -ForegroundColor Yellow
  $retry=(Read-Host 'Try again? (Y/N)').Trim()
  if ($retry -notmatch '^[Yy]') { exit 1 }
}
Write-Host 'Starting Dental Clinic on http://localhost:5000' -ForegroundColor Green
python app.py
