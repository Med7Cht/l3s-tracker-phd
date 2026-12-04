param(
    [string]$TaskName = "L3S PhD Notifier",
    [string]$StartTime = "12:00",
    [int]$RandomWindowMinutes = 180,
    [string]$PythonExe = ""
)

$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$checkScript = Join-Path $scriptDir "check_l3s_phds.py"

if (-not (Test-Path -LiteralPath $checkScript)) {
    throw "Missing check script: $checkScript"
}

if (-not $PythonExe) {
    $defaultPython = "C:\Program Files\Python314\python.exe"
    if (Test-Path -LiteralPath $defaultPython) {
        $PythonExe = $defaultPython
    } else {
        $cmd = Get-Command python -ErrorAction SilentlyContinue
        if ($cmd) { $PythonExe = $cmd.Source } else { throw "Python executable not found. Pass -PythonExe." }
    }
}

if (-not (Test-Path -LiteralPath $PythonExe)) {
    throw "Python executable not found: $PythonExe"
}

$action = New-ScheduledTaskAction -Execute $PythonExe -Argument ('"{0}"' -f $checkScript) -WorkingDirectory $scriptDir
$trigger = New-ScheduledTaskTrigger -Daily -At $StartTime -RandomDelay (New-TimeSpan -Minutes $RandomWindowMinutes)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew
$description = "Check L3S internships for new PhDs or PhDs without a defined student. Runs daily with a random delay to spread requests."

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Description $description | Out-Null
Write-Host "Registered scheduled task '$TaskName'."
Write-Host "Runs daily at $StartTime with random delay up to $RandomWindowMinutes minutes (window: $StartTime to $((Get-Date $StartTime).AddMinutes($RandomWindowMinutes).ToString('HH:mm')))."
Write-Host "Python: $PythonExe"
Write-Host "Script: $checkScript"
