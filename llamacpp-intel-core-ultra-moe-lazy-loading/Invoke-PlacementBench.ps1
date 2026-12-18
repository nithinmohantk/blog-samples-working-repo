<#
.SYNOPSIS
  Runs one model through a fixed set of llama.cpp memory-placement configurations and records speed and memory.

.DESCRIPTION
  For each configuration the script starts llama-completion.exe with the same prompt, seed and token count,
  samples the process working set, the GPU shared and dedicated memory of the process and its disk reads once a
  second, and keeps the full log. A summary.csv is written at the end.

  Nothing is downloaded and nothing outside -OutDir is written.

.EXAMPLE
  .\Invoke-PlacementBench.ps1 -LlamaDir C:\dev\llama-vulkan `
      -Model C:\models\qwen4\UD-IQ3_XXS\Qwen4-35B-A3B-UD-IQ3_XXS-00001-of-00002.gguf

.EXAMPLE
  .\Invoke-PlacementBench.ps1 -LlamaDir C:\dev\llama-vulkan -Model C:\models\m.gguf -DryRun
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $LlamaDir,
    [Parameter(Mandatory)] [string] $Model,
    [string] $OutDir = (Join-Path $PWD ("placement-bench-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [int] $ContextSize = 4096,
    [int] $Tokens = 256,
    [int] $Threads = 4,
    [int] $Repeat = 3,
    [int] $TimeoutSeconds = 1200,
    [string[]] $Only,
    [switch] $DryRun
)

$ErrorActionPreference = 'Stop'
$exe = Join-Path $LlamaDir 'llama-completion.exe'
if (-not $DryRun) {
    if (-not (Test-Path $exe))   { throw "llama-completion.exe not found in $LlamaDir" }
    if (-not (Test-Path $Model)) { throw "Model file not found: $Model" }
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$prompt = 'Write a C# method that parses an ISO 8601 date string and returns null when the input is invalid. Explain each step briefly.'
$common = @('-m', $Model, '-c', $ContextSize, '-n', $Tokens, '-t', $Threads, '--temp', '0', '--seed', '1',
            '-no-cnv', '--no-display-prompt', '-fa', 'auto', '-p', $prompt)
$engram = @('-lm', 'mmap', '-lzm', 'on', '-ot', 'per_layer_token_embd=CPU')

# Each entry changes one thing against the one before it, so a difference can be attributed.
$configs = [ordered]@{
    'A-cpu-only'            = @('-ngl', '0') + $engram
    'B-gpu-fit-default'     = $engram                                   # --fit decides, as most people run it
    'C-gpu-all-cpu-moe'     = @('-ngl', 'all', '-cmoe', '--fit', 'off') + $engram
    'D-ncmoe-30'            = @('-ngl', 'all', '-ncmoe', '30', '--fit', 'off') + $engram
    'E-ncmoe-20'            = @('-ngl', 'all', '-ncmoe', '20', '--fit', 'off') + $engram
    'F-cpu-moe-cache-1024'  = @('-ngl', 'all', '-cmoe', '--moe-cache-mib', '1024', '--fit', 'off') + $engram
    'G-cpu-moe-cache-fit'   = @('-ngl', 'all', '-cmoe', '--moe-cache-fit', '-lzm', 'on')      # no -ot: see the article
    'H-lazy-off'            = @('-ngl', 'all', '-cmoe', '--fit', 'off', '-lm', 'mmap', '-lzm', 'off', '-ot', 'per_layer_token_embd=CPU')
    # For machines where everything may fit: no experts held back, a larger cache, and a CPU share of the misses.
    'I-all-on-gpu'          = @('-ngl', 'all', '--fit', 'off') + $engram
    'J-cpu-moe-cache-4096'  = @('-ngl', 'all', '-cmoe', '--moe-cache-mib', '4096', '--fit', 'off') + $engram
    'K-cache-1024-share-50' = @('-ngl', 'all', '-cmoe', '--moe-cache-mib', '1024', '--moe-cache-cpu-share', '0.5', '--fit', 'off') + $engram
    # llama.cpp warns that CPU overrides with mmap are slower; this is configuration C without mmap.
    'L-cpu-moe-load-none'   = @('-ngl', 'all', '-cmoe', '--fit', 'off', '-lm', 'none', '-ot', 'per_layer_token_embd=CPU')
}

function Get-GpuProcessMemoryMiB([int] $ProcessId, [string] $Kind) {
    try {
        $samples = (Get-Counter "\GPU Process Memory(pid_${ProcessId}_*)\$Kind Usage" -ErrorAction Stop).CounterSamples
        return [math]::Round((($samples | Measure-Object CookedValue -Sum).Sum) / 1MB)
    } catch { return $null }
}

function Invoke-One([string] $Name, [object[]] $Extra, [int] $Round) {
    $log = Join-Path $OutDir "$Name-run$Round.log"
    $arguments = @($common + $Extra | ForEach-Object { $_.ToString() })
    if ($DryRun) { "{0}: llama-completion.exe {1}" -f $Name, ($arguments -join ' '); return $null }

    # One quoted argument string: works in Windows PowerShell 5.1 (.NET Framework) and PowerShell 7 alike.
    $info = [System.Diagnostics.ProcessStartInfo]::new($exe)
    $info.Arguments = ($arguments | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' '
    $info.RedirectStandardOutput = $true; $info.RedirectStandardError = $true; $info.UseShellExecute = $false
    $process = [System.Diagnostics.Process]::new(); $process.StartInfo = $info
    $output = [System.Text.StringBuilder]::new()
    $handler = { if ($null -ne $EventArgs.Data) { [void] $Event.MessageData.AppendLine($EventArgs.Data) } }
    $subscriptions = @(
        Register-ObjectEvent $process OutputDataReceived -Action $handler -MessageData $output
        Register-ObjectEvent $process ErrorDataReceived  -Action $handler -MessageData $output)
    $clock = [System.Diagnostics.Stopwatch]::StartNew()
    [void] $process.Start(); $process.BeginOutputReadLine(); $process.BeginErrorReadLine()

    $peak = @{ WorkingSet = 0; Private = 0; GpuShared = 0; GpuDedicated = 0 }; $readBytes = 0; $timedOut = $false
    while (-not $process.WaitForExit(1000)) {
        try {
            $process.Refresh()
            $peak.WorkingSet = [math]::Max($peak.WorkingSet, [math]::Round($process.WorkingSet64 / 1MB))
            $peak.Private    = [math]::Max($peak.Private,    [math]::Round($process.PrivateMemorySize64 / 1MB))
            $io = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.Id)" -Property ReadTransferCount -ErrorAction SilentlyContinue
            if ($io) { $readBytes = [uint64] $io.ReadTransferCount }
            foreach ($kind in 'Shared', 'Dedicated') {
                $value = Get-GpuProcessMemoryMiB $process.Id $kind
                if ($null -ne $value) { $peak["Gpu$kind"] = [math]::Max($peak["Gpu$kind"], $value) }
            }
        } catch { }
        if ($clock.Elapsed.TotalSeconds -gt $TimeoutSeconds) { $process.Kill(); $timedOut = $true; break }
    }
    $process.WaitForExit(); $clock.Stop()
    $subscriptions | ForEach-Object { Unregister-Event -SourceIdentifier $_.Name; Remove-Job $_ -Force }
    $text = $output.ToString(); Set-Content -Path $log -Value $text -Encoding utf8

    $rate = { param($pattern) if ($text -match $pattern) { [double] $Matches[1] } else { $null } }
    [pscustomobject]@{
        Config            = $Name
        Run               = $Round
        ExitCode          = $process.ExitCode
        TimedOut          = $timedOut
        Seconds           = [math]::Round($clock.Elapsed.TotalSeconds, 1)
        PromptTokPerSec   = & $rate 'prompt eval time =.*?([\d.]+) tokens per second'
        GenTokPerSec      = & $rate '(?<!prompt )eval time =.*?([\d.]+) tokens per second'
        LoadMs            = & $rate 'load time =\s*([\d.]+) ms'
        PeakWorkingSetMiB = $peak.WorkingSet
        PeakPrivateMiB    = $peak.Private
        PeakGpuSharedMiB  = $peak.GpuShared
        PeakGpuDedicatedMiB = $peak.GpuDedicated
        ReadFromDiskMiB   = [math]::Round($readBytes / 1MB)
        Log               = Split-Path $log -Leaf
    }
}

# Native tools write banners to the error stream; under 'Stop' Windows PowerShell 5.1 turns that into an exception.
function Invoke-Tool([string] $Path, [string[]] $ToolArgs) {
    $previous = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & $Path @ToolArgs 2>&1 | ForEach-Object { "$_" } } finally { $ErrorActionPreference = $previous }
}

# What the machine is, without names or serial numbers.
if (-not $DryRun) {
    $os = Get-CimInstance Win32_OperatingSystem
    @(
        "date: $(Get-Date -Format o)"
        "cpu: $((Get-CimInstance Win32_Processor).Name)"
        "ram_mib: $([math]::Round($os.TotalVisibleMemorySize / 1KB)) free_mib: $([math]::Round($os.FreePhysicalMemory / 1KB))"
        "gpu: $((Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + ' driver ' + $_.DriverVersion }) -join '; ')"
        "os: $($os.Caption) build $($os.BuildNumber)"
        "power: $((Get-CimInstance -Namespace root\cimv2\power -ClassName Win32_PowerPlan -Filter 'IsActive=true' -ErrorAction SilentlyContinue).ElementName) ac=$((Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue).BatteryStatus)"
        "model_file_mib: $([math]::Round((Get-Item $Model).Length / 1MB))"
        "powershell: $($PSVersionTable.PSVersion)"
        "llama: $(Invoke-Tool (Join-Path $LlamaDir 'llama-cli.exe') @('--version') | Select-Object -First 1)"
        "devices:"; (Invoke-Tool (Join-Path $LlamaDir 'llama-cli.exe') @('--list-devices'))
    ) | Set-Content (Join-Path $OutDir 'machine.txt') -Encoding utf8
}

$results = foreach ($name in $configs.Keys) {
    if ($Only -and $name -notin $Only) { continue }
    foreach ($round in 1..$Repeat) {
        $row = Invoke-One $name $configs[$name] $round
        if ($row) { $row | Format-List Config, Run, ExitCode, GenTokPerSec, PromptTokPerSec, PeakWorkingSetMiB, PeakGpuSharedMiB, ReadFromDiskMiB | Out-Host; $row }
        elseif ($DryRun) { break }
        if ($row -and $row.ExitCode -ne 0) { break }      # a configuration that does not load is not retried
    }
}
if (-not $DryRun) {
    $results | Export-Csv (Join-Path $OutDir 'summary.csv') -NoTypeInformation -Encoding utf8
    "Results in $OutDir"
}
