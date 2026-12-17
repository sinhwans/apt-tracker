$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BatPath = Join-Path $ScriptDir "run_naver_weekly.bat"
$TaskName = "WeeklyNaverListingsPush"

$Action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$BatPath`"" -WorkingDirectory $ScriptDir
$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 09:00AM
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "==========================================================" -ForegroundColor Green
Write-Host " Windows Task Scheduler Registered!" -ForegroundColor Green
Write-Host " - Task Name : $TaskName"
Write-Host " - Schedule  : Every Monday at 09:00 AM"
Write-Host " - Command   : $BatPath"
Write-Host "==========================================================" -ForegroundColor Green
