
$ErrorActionPreference = "Stop"

Set-Location (Split-Path -Parent $PSScriptRoot)

$api = "http://127.0.0.1:8080"

function Get-Stats {
    Invoke-RestMethod "$api/api/v1/dashboard/stats" -TimeoutSec 30
}

function Invoke-DatabaseQuery {
    param([string]$Query)

    $output = docker compose exec -T postgres psql `
        -U opspulse -d opspulse -t -A `
        -v ON_ERROR_STOP=1 -c $Query

    if ($LASTEXITCODE -ne 0) {
        throw "Database query failed"
    }

    return $output
}

$scenarios = @(
    @{ Name = "Normal"; Devices = 20; Interval = 1; Duration = 60 },
    @{ Name = "High"; Devices = 50; Interval = 1; Duration = 60 },
    @{ Name = "Burst"; Devices = 100; Interval = 0.5; Duration = 60 }
)

$results = @()

docker compose stop simulator

if ($LASTEXITCODE -ne 0) {
    throw "Could not stop simulator"
}

foreach ($scenario in $scenarios) {

    Write-Host "`n====================================" -ForegroundColor Cyan
    Write-Host "BENCHMARK: $($scenario.Name)"
    Write-Host "Devices: $($scenario.Devices)"
    Write-Host "Interval: $($scenario.Interval)"
    Write-Host "===================================="

    $before = Get-Stats

    if (($before.processing.pending + $before.processing.processing) -gt 0) {
        throw "Existing processing backlog. Drain it before benchmarking."
    }

    $startedAt = (Get-Date).ToUniversalTime().ToString("o")
    $timer = [System.Diagnostics.Stopwatch]::StartNew()

    docker compose run --rm --no-deps simulator `
        python -m simulator.main `
        --api-url http://api:8000 `
        --devices $scenario.Devices `
        --interval $scenario.Interval `
        --batch-size 100 `
        --duration $scenario.Duration `
        --seed 42

    $simulatorExit = $LASTEXITCODE
    $timer.Stop()

    if ($simulatorExit -ne 0) {
        throw "Benchmark simulator failed"
    }

    $elapsed = $timer.Elapsed.TotalSeconds
    $afterLoad = Get-Stats

    $accepted = $afterLoad.events.total - $before.events.total
    $backlog = $afterLoad.processing.pending + `
               $afterLoad.processing.processing

    $drainTimer = [System.Diagnostics.Stopwatch]::StartNew()

    do {
        $current = Get-Stats

        $remaining = $current.processing.pending + `
                     $current.processing.processing

        if ($remaining -eq 0) {
            break
        }

        Start-Sleep -Seconds 2

    } while ($drainTimer.Elapsed.TotalSeconds -lt 120)

    $drainTimer.Stop()

    $endedAt = (Get-Date).ToUniversalTime().ToString("o")

    $latencyQuery = @"
SELECT json_build_object(
    'samples', COUNT(*),
    'avg_ms', ROUND(AVG(
        EXTRACT(EPOCH FROM (j.completed_at - e.received_at)) * 1000
    )::numeric, 2),
    'p50_ms', ROUND((percentile_cont(0.50) WITHIN GROUP (
        ORDER BY EXTRACT(EPOCH FROM (j.completed_at - e.received_at)) * 1000
    ))::numeric, 2),
    'p95_ms', ROUND((percentile_cont(0.95) WITHIN GROUP (
        ORDER BY EXTRACT(EPOCH FROM (j.completed_at - e.received_at)) * 1000
    ))::numeric, 2),
    'p99_ms', ROUND((percentile_cont(0.99) WITHIN GROUP (
        ORDER BY EXTRACT(EPOCH FROM (j.completed_at - e.received_at)) * 1000
    ))::numeric, 2)
)
FROM events e
JOIN processing_jobs j ON e.event_id = j.event_id
WHERE e.received_at >= '$startedAt'
AND e.received_at <= '$endedAt'
AND j.status = 'completed';
"@

    $latency = Invoke-DatabaseQuery $latencyQuery | ConvertFrom-Json

    $result = [PSCustomObject]@{
        Scenario = $scenario.Name
        Devices = $scenario.Devices
        NominalEPS = $scenario.Devices / $scenario.Interval
        AcceptedEvents = $accepted
        ElapsedSeconds = [math]::Round($elapsed, 2)
        ActualEPS = [math]::Round($accepted / $elapsed, 2)
        BacklogAfterLoad = $backlog
        RemainingBacklog = $remaining
        ObservedDrainSeconds = [math]::Round(
            $drainTimer.Elapsed.TotalSeconds, 2
        )
        NewFailedJobs = $current.processing.failed - `
                        $before.processing.failed
        LatencySamples = $latency.samples
        AverageLatencyMs = $latency.avg_ms
        P50LatencyMs = $latency.p50_ms
        P95LatencyMs = $latency.p95_ms
        P99LatencyMs = $latency.p99_ms
    }

    $results += $result

    $result | Format-List

    if ($remaining -gt 0) {
        Write-Warning "Backlog did not drain within 120 seconds."
        break
    }
}

New-Item -ItemType Directory -Force .\docs | Out-Null

$results | Export-Csv `
    -Path .\docs\benchmark_results.csv `
    -NoTypeInformation

$results | ConvertTo-Json -Depth 5 |
    Set-Content .\docs\benchmark_results.json

Write-Host "`nFINAL BENCHMARK RESULTS" -ForegroundColor Green

$results | Format-Table `
    Scenario, Devices, AcceptedEvents, ActualEPS, `
    P95LatencyMs, P99LatencyMs, RemainingBacklog, NewFailedJobs

Write-Host "`nResults saved in docs/benchmark_results.csv"
