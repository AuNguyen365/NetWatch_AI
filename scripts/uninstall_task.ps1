# Gỡ bỏ tác vụ NetWatch AI khỏi Windows Task Scheduler
param(
    [string]$TaskName = "NetWatch_AI_Hourly"
)

$ErrorActionPreference = "Stop"

$Existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($null -eq $Existing) {
    Write-Host "Không tìm thấy tác vụ '$TaskName' trong Task Scheduler." -ForegroundColor Yellow
    exit 0
}

Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
Write-Host "Đã gỡ bỏ tác vụ '$TaskName'." -ForegroundColor Green
