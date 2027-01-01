param(
    [string]$Time = "09:00",
    [string]$TaskName = "GetAJob - Veille quotidienne"
)

$ErrorActionPreference = "Stop"

$ProjectDir = (Resolve-Path "$PSScriptRoot\..").Path
$PythonExe = Join-Path $ProjectDir "venv\Scripts\python.exe"
$ScriptPath = Join-Path $ProjectDir "run_daily.py"

if (-not (Test-Path $PythonExe)) {
    throw "Python introuvable : $PythonExe"
}
if (-not (Test-Path $ScriptPath)) {
    throw "Script introuvable : $ScriptPath"
}

$Action = New-ScheduledTaskAction `
    -Execute $PythonExe `
    -Argument $ScriptPath `
    -WorkingDirectory $ProjectDir

# Déclenchement quotidien à l'heure choisie
$DailyTrigger = New-ScheduledTaskTrigger -Daily -At $Time

# StartWhenAvailable : exécute la tâche dès le prochain démarrage/réveil si l'heure est passée
$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $DailyTrigger `
    -Settings $Settings `
    -Description "Collecte les offres d'emploi, score avec Gemini et génère les lettres de motivation (1x/jour)." `
    -Force

Write-Host "Tâche '$TaskName' planifiée chaque jour à $Time (avec rattrapage au démarrage)."
