param(
    [ValidateSet('start', 'stop')]
    [string]$Action = 'start'
)

$processStatePath = Join-Path $PSScriptRoot 'Start-Local-LLama.process.json'

function Get-TrackedLlamaProcess {
    if (-not (Test-Path -LiteralPath $processStatePath)) {
        return $null
    }

    $state = Get-Content -LiteralPath $processStatePath -Raw | ConvertFrom-Json
    if ($null -eq $state) {
        Remove-Item -LiteralPath $processStatePath
        return $null
    }

    $processId = 0
    $startTimeUtcTicks = 0L
    $validProcessId = [int]::TryParse([string]$state.ProcessId, [ref]$processId)
    $validStartTime = [long]::TryParse([string]$state.StartTimeUtcTicks, [ref]$startTimeUtcTicks)
    if (-not $validProcessId -or -not $validStartTime -or $processId -le 0 -or $startTimeUtcTicks -le 0) {
        Remove-Item -LiteralPath $processStatePath
        return $null
    }

    $trackedProcess = Get-Process | Where-Object { $_.Id -eq $processId } | Select-Object -First 1
    if ($null -eq $trackedProcess) {
        Remove-Item -LiteralPath $processStatePath
        return $null
    }

    $trackedProcessStartTime = $trackedProcess.StartTime
    if ($null -eq $trackedProcessStartTime) {
        Remove-Item -LiteralPath $processStatePath
        return $null
    }

    if ($trackedProcessStartTime.ToUniversalTime().Ticks -ne $startTimeUtcTicks) {
        Remove-Item -LiteralPath $processStatePath
        return $null
    }

    return $trackedProcess
}

if ($Action -eq 'stop') {
    $trackedProcess = Get-TrackedLlamaProcess
    if ($null -eq $trackedProcess) {
        Write-Output 'No llama process started by this script is running.'
        return
    }

    Stop-Process -Id $trackedProcess.Id -Force -ErrorAction Stop
    Remove-Item -LiteralPath $processStatePath
    Write-Output "Stopped llama process (PID $($trackedProcess.Id))."
    return
}

$existingProcess = Get-TrackedLlamaProcess
if ($null -ne $existingProcess) {
    throw "A llama process started by this script is already running (PID $($existingProcess.Id)). Run this script with 'stop' first."
}

$arguments = [System.Collections.Generic.List[string]]::new()
$arguments.Add('serve')

function Add-OptionalArgument {
    param(
        [System.Collections.Generic.List[string]]$Arguments,
        [string]$Option,
        [AllowNull()][string]$Value
    )

    if ([string]::IsNullOrWhiteSpace($Value) -or $Value.ToLowerInvariant().Trim() -in @('dummy', '<null>', '<none>')) {
        return
    }

    $Arguments.Add($Option)
    $Arguments.Add($Value)
}

Add-OptionalArgument $arguments '-hf' $env:LLAMA_CPP_SERVER_MODEL
$arguments.Add('--host')
$arguments.Add('0.0.0.0')
Add-OptionalArgument $arguments '--api_key' $env:LLAMA_CPP_SERVER_API_KEY
Add-OptionalArgument $arguments '--port' $env:LLAMA_CPP_SERVER_PORT
Add-OptionalArgument $arguments '--ctx-size' $env:LLAMA_CPP_SERVER_CTX_SIZE
$arguments.Add('--tools')
$arguments.Add('all')

function ConvertTo-WindowsArgument {
    param([string]$Value)

    $escaped = [regex]::Replace($Value, '(\\*)"', '$1$1\"')
    $escaped = [regex]::Replace($escaped, '(\\+)$', '$1$1')
    return '"' + $escaped + '"'
}

$llamaCommand = Get-Command llama -CommandType Application -ErrorAction Stop | Select-Object -First 1
$commandLineArguments = ($arguments | ForEach-Object { ConvertTo-WindowsArgument $_ }) -join ' '
$serverProcess = Start-Process -FilePath $llamaCommand.Source -ArgumentList $commandLineArguments -NoNewWindow -PassThru -ErrorAction Stop
$serverState = @{
    ProcessId = $serverProcess.Id
    StartTimeUtcTicks = $serverProcess.StartTime.ToUniversalTime().Ticks
}
$serverState | ConvertTo-Json -Compress | Set-Content -LiteralPath $processStatePath -Encoding Ascii
Write-Output "Started llama process (PID $($serverProcess.Id)). Run this script with 'stop' to stop it."
