param(
    [switch]$Smoke,
    [string]$Python = 'C:\Users\arseniy\AppData\Local\Programs\Python\Python312\python.exe',
    [string]$StarCraft = 'H:\StarCraft II'
)

$ErrorActionPreference = 'Stop'
$repo = Join-Path $PSScriptRoot 'epymarl'
$compat = Join-Path $PSScriptRoot '.venv\epymarl-compat'
$previousPythonPath = $env:PYTHONPATH
$previousSc2Path = $env:SC2PATH
$steps = 500000
$saveInterval = 50000
$seeds = 1..5
$mode = 'full'
if ($Smoke) {
    $steps = 10000
    $saveInterval = 5000
    $seeds = @(1)
    $mode = 'smoke'
}

$map = '2m_vs_1z'
$mapFile = Join-Path $StarCraft "Maps\SMAC_Maps\$map.SC2Map"
if (-not (Test-Path -LiteralPath $mapFile -PathType Leaf)) {
    throw "Map file not found: $mapFile"
}

$timestamp = Get-Date -Format 'yyyy-MM-dd_HH-mm-ss-fff'
$batchDir = Join-Path $repo "results\batches\${mode}_$timestamp"
New-Item -ItemType Directory -Path $batchDir | Out-Null
$runs = foreach ($algorithm in @('qmix', 'mappo')) {
    foreach ($seed in $seeds) {
        [pscustomobject]@{ Algorithm = $algorithm; Seed = $seed; Map = $map; Steps = $steps }
    }
}
ConvertTo-Json -InputObject @($runs) | Set-Content (Join-Path $batchDir 'runs.json')

Push-Location $repo
try {
    $env:SC2PATH = $StarCraft
    if (Test-Path -LiteralPath $compat -PathType Container) {
        $env:PYTHONPATH = if ($previousPythonPath) { "$compat;$previousPythonPath" } else { $compat }
    }
    foreach ($run in $runs) {
        $algorithm = $run.Algorithm
        $seed = $run.Seed
        $runDir = Join-Path $batchDir "${algorithm}_seed$seed"
        New-Item -ItemType Directory -Path $runDir | Out-Null
        $cli = @(
            'src/main.py', "--config=$algorithm", '--env-config=sc2',
            "--file_storage=$(Join-Path $runDir 'sacred')", 'with',
            "env_args.map_name=$map", "seed=$seed", "t_max=$steps",
            'save_model=True', "save_model_interval=$saveInterval", "local_results_path=$runDir"
        )
        ConvertTo-Json -InputObject $cli | Set-Content (Join-Path $runDir 'arguments.json')
        Write-Host "Running $algorithm, seed $seed, $steps steps. Output: $runDir"
        & $Python @cli
        if ($LASTEXITCODE -ne 0) {
            throw "EPyMARL failed for $algorithm seed $seed (exit $LASTEXITCODE). See $runDir and results\sacred."
        }
        $checkpoints = Get-ChildItem -LiteralPath (Join-Path $runDir 'models') -Directory -Recurse |
            Where-Object { $_.Name -match '^\d+$' } | Sort-Object { [long]$_.Name }
        $finalCheckpoint = $checkpoints | Select-Object -Last 1
        if (-not $finalCheckpoint -or [long]$finalCheckpoint.Name -lt $steps) {
            throw "Final checkpoint missing for $algorithm seed $seed."
        }
        Write-Host "Final checkpoint: $($finalCheckpoint.FullName)"
    }
    & $Python (Join-Path $PSScriptRoot 'plot-smac.py') $batchDir
    if ($LASTEXITCODE -ne 0) {
        throw "Plot generation failed (exit $LASTEXITCODE). Results: $batchDir"
    }
} finally {
    $env:PYTHONPATH = $previousPythonPath
    $env:SC2PATH = $previousSc2Path
    Pop-Location
}
