$ErrorActionPreference = "Stop"

$stopwatch = [System.Diagnostics.Stopwatch]::StartNew()
$results = @()

function Fail-Verify {
    param(
        [string]$StepName,
        [int]$ExitCode
    )
    $stopwatch.Stop()
    $elapsed = [math]::Round($stopwatch.Elapsed.TotalSeconds, 2)
    Write-Host ""
    Write-Host "=== RESUMEN DE VERIFICACION (FALLIDO) ===" -ForegroundColor Red
    foreach ($item in $results) {
        Write-Host (" - {0}: {1}" -f $item.Step, $item.Status)
    }
    Write-Host (" - {0}: FALLO (codigo {1})" -f $StepName, $ExitCode) -ForegroundColor Red
    Write-Host ("Tiempo total transcurrido: {0:N2} s" -f $elapsed)
    exit $ExitCode
}

Write-Host "[1/3] Ejecutando ruff check tooling..." -ForegroundColor Cyan
& .\.venv\Scripts\ruff.exe check tooling
$ruffExit = $LASTEXITCODE
if ($ruffExit -ne 0) {
    Fail-Verify -StepName "ruff check tooling" -ExitCode $ruffExit
}
$results += [PSCustomObject]@{ Step = "ruff check tooling"; Status = "OK" }

Write-Host ""
Write-Host "[2/3] Ejecutando pytest con cobertura..." -ForegroundColor Cyan
& .\.venv\Scripts\pytest.exe tooling/tests --cov=vfp_migrator --cov-report=term-missing
$pytestExit = $LASTEXITCODE
if ($pytestExit -ne 0) {
    Fail-Verify -StepName "pytest tooling/tests" -ExitCode $pytestExit
}
$results += [PSCustomObject]@{ Step = "pytest tooling/tests"; Status = "OK" }

Write-Host ""
Write-Host "[3/3] Ejecutando typecheck y lint en web/..." -ForegroundColor Cyan
$webFailedStep = $null
$webExitCode = 0
Push-Location web
try {
    npm.cmd run typecheck
    if ($LASTEXITCODE -ne 0) {
        $webFailedStep = "web: npm.cmd run typecheck"
        $webExitCode = $LASTEXITCODE
    } else {
        $results += [PSCustomObject]@{ Step = "web: npm.cmd run typecheck"; Status = "OK" }
        npm.cmd run lint
        if ($LASTEXITCODE -ne 0) {
            $webFailedStep = "web: npm.cmd run lint"
            $webExitCode = $LASTEXITCODE
        } else {
            $results += [PSCustomObject]@{ Step = "web: npm.cmd run lint"; Status = "OK" }
        }
    }
} finally {
    Pop-Location
}

if ($null -ne $webFailedStep) {
    Fail-Verify -StepName $webFailedStep -ExitCode $webExitCode
}

$stopwatch.Stop()
$elapsed = [math]::Round($stopwatch.Elapsed.TotalSeconds, 2)

Write-Host ""
Write-Host "=== RESUMEN DE VERIFICACION (EXITOSO) ===" -ForegroundColor Green
foreach ($item in $results) {
    Write-Host (" - {0}: {1}" -f $item.Step, $item.Status)
}
Write-Host ("Tiempo total transcurrido: {0:N2} s" -f $elapsed)
exit 0
