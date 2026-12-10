# Đăng ký tác vụ tự động chạy mỗi giờ trên Windows Task Scheduler
param(
    [string]$TaskName = "NetWatch_AI_Hourly",
    [int]$IntervalHours = 1
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = (Resolve-Path (Join-Path $ScriptDir "..")).Path
$RunnerScript = Join-Path $ScriptDir "run_netwatch.ps1"

if (-not (Test-Path $RunnerScript)) {
    throw "Không tìm thấy script chạy: $RunnerScript"
}

$Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$RunnerScript`""
$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $Arguments -WorkingDirectory $ProjectRoot

$Trigger = New-ScheduledTaskTrigger `
    -Once `
    -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Hours $IntervalHours) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited

try {
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $Action `
        -Trigger $Trigger `
        -Settings $Settings `
        -Principal $Principal `
        -Description "NetWatch AI: Tự động đo mạng, phân tích bằng 2 AI Agent và gửi cảnh báo mỗi $IntervalHours giờ." `
        -Force | Out-Null
} catch {
    # Fallback nếu tài khoản không cho phép LogonType S4U (Interactive chỉ chạy khi đăng nhập)
    $InteractivePrincipal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $Action `
        -Trigger $Trigger `
        -Settings $Settings `
        -Principal $InteractivePrincipal `
        -Description "NetWatch AI: Tự động đo mạng, phân tích bằng 2 AI Agent và gửi cảnh báo mỗi $IntervalHours giờ." `
        -Force | Out-Null
}

Write-Host "Đã đăng ký thành công tác vụ '$TaskName' (chạy mỗi $IntervalHours giờ)." -ForegroundColor Green
Write-Host "Bạn có thể kiểm tra trong Task Scheduler hoặc chạy thử ngay bằng lệnh:"
Write-Host "  Start-ScheduledTask -TaskName `"$TaskName`"" -ForegroundColor Cyan
