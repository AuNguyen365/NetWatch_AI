# Chạy 1 chu kỳ NetWatch AI (dùng cho Windows Task Scheduler hoặc chạy tay)
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = (Resolve-Path (Join-Path $ScriptDir "..")).Path
Set-Location $ProjectRoot

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (Test-Path $VenvPython) {
    $PythonExe = $VenvPython
} else {
    $PythonExe = "python"
}

$LogsDir = Join-Path $ProjectRoot "logs"
if (-not (Test-Path $LogsDir)) {
    New-Item -ItemType Directory -Path $LogsDir | Out-Null
}
$TaskLog = Join-Path $LogsDir "task_scheduler.log"

$Timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $TaskLog -Value "[$Timestamp] Bắt đầu chạy NetWatch AI..." -Encoding UTF8

# Python in tiếng Việt dạng UTF-8; PowerShell cũng phải đọc đầu ra theo UTF-8
$env:PYTHONIOENCODING = "utf-8"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

# Trên PowerShell 5.1, khi gộp stderr (2>&1) với $ErrorActionPreference = "Stop",
# chỉ một dòng cảnh báo Python in ra stderr cũng làm script dừng giữa chừng.
# Vì vậy tạm chuyển sang "Continue" và đổi từng dòng thành chuỗi trước khi ghi log.
$ErrorActionPreference = "Continue"
& $PythonExe (Join-Path $ProjectRoot "main.py") run @args 2>&1 |
    ForEach-Object {
        if ($_ -is [System.Management.Automation.ErrorRecord]) { "$($_.TargetObject)" } else { "$_" }
    } |
    Out-File -FilePath $TaskLog -Append -Encoding UTF8
$ExitCode = $LASTEXITCODE
$ErrorActionPreference = "Stop"

$EndTime = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $TaskLog -Value "[$EndTime] Kết thúc với mã thoát: $ExitCode" -Encoding UTF8
exit $ExitCode
