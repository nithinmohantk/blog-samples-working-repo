<#
.SYNOPSIS
  Lab for WSL containers (wslc): build and run a .NET and a Python image, measure file I/O on each kind of
  storage, check networking, and probe the commands Docker users expect. Runs the same steps with Docker
  when a working docker CLI is present, so the two can be compared on one machine.

.DESCRIPTION
  The script changes nothing outside its own containers, images, volumes and a work folder under %TEMP%.
  It does not install or update WSL: if wslc is missing it says so and stops.
  Every step records its exit code, duration and trimmed output, and a failed step does not stop the run.
  User name, computer name and IP addresses are masked in the output file.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\lab.ps1                 # everything
  powershell -ExecutionPolicy Bypass -File .\lab.ps1 -Only io        # one section: info, build, run, io, net, compat
  powershell -ExecutionPolicy Bypass -File .\lab.ps1 -Cleanup        # remove what the lab created
#>
[CmdletBinding()]
param(
    [ValidateSet('all', 'info', 'build', 'run', 'io', 'net', 'compat')] [string]$Only = 'all',
    [switch]$Cleanup,
    [int]$SmallFiles = 5000,
    [int]$LargeMiB = 512
)

$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$work = Join-Path $env:TEMP 'wslc-lab'
$out = Join-Path $here ("results-{0}.txt" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
$prefix = 'wslclab'
New-Item -ItemType Directory -Force -Path $work | Out-Null

function Mask([string]$text) {
    if (-not $text) { return '' }
    $t = $text.Replace($env:USERNAME, '<user>').Replace($env:COMPUTERNAME, '<computer>')
    $t = [regex]::Replace($t, '\b(?:\d{1,3}\.){3}\d{1,3}\b', '<ip>')
    return [regex]::Replace($t, '\b(?:[0-9a-fA-F]{1,4}:){3,7}[0-9a-fA-F]{1,4}\b', '<ip6>')
}

function Say([string]$line) {
    $masked = Mask $line
    Write-Host $masked
    Add-Content -Path $out -Value $masked -Encoding utf8
}

# Runs one command line, never throws, and reports exit code, seconds and the last lines of output.
function Step([string]$label, [string]$exe, [string[]]$arguments, [int]$tail = 6, [int]$timeoutSec = 900) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $exe
    $psi.Arguments = ($arguments | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' '
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        $p = [System.Diagnostics.Process]::Start($psi)
        $stdout = $p.StandardOutput.ReadToEndAsync(); $stderr = $p.StandardError.ReadToEndAsync()
        if (-not $p.WaitForExit($timeoutSec * 1000)) { try { $p.Kill() } catch {}; $code = 'timeout' } else { $code = $p.ExitCode }
        $text = ($stdout.Result + "`n" + $stderr.Result).Trim()
    } catch {
        $code = 'not-started'; $text = $_.Exception.Message
    }
    $watch.Stop()
    $lines = @($text -split "`r?`n" | Where-Object { $_.Trim() })
    Say ("[{0}] exit {1} in {2:N1} s | {3} {4}" -f $label, $code, $watch.Elapsed.TotalSeconds, (Split-Path -Leaf $exe), $psi.Arguments)
    foreach ($l in ($lines | Select-Object -Last $tail)) { Say ("      " + $l.Substring(0, [Math]::Min(220, $l.Length))) }
    return [pscustomobject]@{ Code = $code; Seconds = $watch.Elapsed.TotalSeconds; Text = $text }
}

function Have([string]$name) { return [bool](Get-Command $name -ErrorAction SilentlyContinue) }

function WaitHttp([string]$url, [int]$seconds = 30) {
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    while ($watch.Elapsed.TotalSeconds -lt $seconds) {
        try { $r = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 3; return [pscustomobject]@{ Ok = $true; Seconds = $watch.Elapsed.TotalSeconds; Body = $r.Content } }
        catch { Start-Sleep -Milliseconds 200 }
    }
    return [pscustomobject]@{ Ok = $false; Seconds = $watch.Elapsed.TotalSeconds; Body = '' }
}

$engines = @()
if (Have 'wslc') { $engines += 'wslc' }
if (Have 'docker') {
    $probe = Step 'docker-probe' 'docker' @('version', '--format', '{{.Server.Version}}') 2 30
    if ($probe.Code -eq 0) { $engines += 'docker' } else { Say 'docker CLI found but no engine answered; Docker comparison skipped' }
}

function RemoveLabObjects {
    foreach ($e in $engines) {
        foreach ($c in @('dotnet', 'python', 'web', 'io')) { Step "cleanup-$e" $e @('container', 'rm', '-f', "$prefix-$c") 1 60 | Out-Null }
        foreach ($i in @('dotnet', 'python')) { Step "cleanup-$e" $e @('image', 'rm', "$prefix-$i") 1 60 | Out-Null }
        foreach ($v in @('named', 'vhd')) { Step "cleanup-$e" $e @('volume', 'rm', "$prefix-$v") 1 60 | Out-Null }
    }
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}

if ($Cleanup) { RemoveLabObjects; Say 'cleanup finished'; return }
if (-not (Have 'wslc')) { Say 'wslc was not found. WSL 3.0 or later provides it (wsl --update). Nothing was changed.'; return }

function Section([string]$name) { return ($Only -eq 'all' -or $Only -eq $name) }

if (Section 'info') {
    Say '## info'
    $os = Get-CimInstance Win32_OperatingSystem
    $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
    Say ("Windows {0} build {1} | {2} | {3} logical processors | {4:N0} GB RAM" -f $os.Caption, $os.BuildNumber, $cpu.Name.Trim(), $cpu.NumberOfLogicalProcessors, ($os.TotalVisibleMemorySize / 1MB))
    Step 'wsl-version' 'wsl' @('--version') 8 60 | Out-Null
    Step 'wslc-version' 'wslc' @('version') 8 60 | Out-Null
    Step 'wslc-help' 'wslc' @('--help') 40 60 | Out-Null
    if ($engines -contains 'docker') { Step 'docker-version' 'docker' @('version', '--format', 'client {{.Client.Version}} server {{.Server.Version}} {{.Server.Os}}') 2 60 | Out-Null }
    $vpn = @(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'Up' -and $_.InterfaceDescription -match 'VPN|WireGuard|TAP|Tunnel|AnyConnect|GlobalProtect|Fortinet|Zscaler|Tailscale' })
    Say ("VPN-like adapters that are up: {0}" -f ($(if ($vpn) { ($vpn | ForEach-Object { $_.InterfaceDescription }) -join '; ' } else { 'none' })))
}

if (Section 'build') {
    Say '## build: a .NET 10 multi-stage image and a Python image (first build pulls base images; second build shows the cache)'
    foreach ($e in $engines) {
        foreach ($app in @('dotnet', 'python')) {
            $ctx = Join-Path $here "apps\$app"
            $file = Join-Path $ctx 'Containerfile'
            Step "$e build $app cold" $e @('build', '-t', "$prefix-$app", '-f', $file, $ctx) 4 1800 | Out-Null
            Step "$e build $app again" $e @('build', '-t', "$prefix-$app", '-f', $file, $ctx) 2 600 | Out-Null
        }
        Step "$e images" $e @('image', 'ls') 12 60 | Out-Null
    }
}

if (Section 'run') {
    Say '## run: start each service, time to first HTTP 200 from Windows, logs, exec, stop'
    $port = 18080
    foreach ($e in $engines) {
        foreach ($app in @(@{ n = 'dotnet'; p = 8080 }, @{ n = 'python'; p = 8000 })) {
            $port++
            $name = "$prefix-$($app.n)"
            $start = Step "$e run $($app.n)" $e @('run', '-d', '--rm', '-p', "${port}:$($app.p)", '--name', $name, $name) 2 120
            if ($start.Code -eq 0) {
                $hit = WaitHttp "http://localhost:$port/"
                Say ("      first HTTP 200 from Windows after {0:N2} s: {1} | body {2}" -f $hit.Seconds, $hit.Ok, $hit.Body)
                Step "$e exec" $e @('exec', $name, 'uname', '-sr') 2 60 | Out-Null
                Step "$e logs" $e @('container', 'logs', $name) 3 60 | Out-Null
            }
            Step "$e stop" $e @('container', 'stop', $name) 1 120 | Out-Null
        }
    }
}

if (Section 'io') {
    Say "## io: $SmallFiles small files written, listed and read, then one $LargeMiB MiB file written and read, on each kind of storage"
    $hostDir = Join-Path $work 'bind'
    New-Item -ItemType Directory -Force -Path $hostDir | Out-Null
    # The benchmark runs inside the container, so both engines execute identical work. fsync at the end of each write phase.
    $bench = @"
set -e; d=/data/bench; rm -rf `$d; mkdir -p `$d; cd `$d
t() { s=`$(date +%s.%N); "`$@"; e=`$(date +%s.%N); awk -v s=`$s -v e=`$e 'BEGIN{printf "%.2f", e-s}'; }
w() { i=0; while [ `$i -lt $SmallFiles ]; do echo "row `$i 0123456789012345678901234567890123456789" > f`$i.txt; i=`$((i+1)); done; sync; }
r() { cat f*.txt > /dev/null; }
l() { ls -l > /dev/null; }
echo "small write `$(t w) s | list `$(t l) s | read `$(t r) s"
bw() { dd if=/dev/zero of=big.bin bs=1M count=$LargeMiB conv=fsync 2>/dev/null; }
br() { dd if=big.bin of=/dev/null bs=1M 2>/dev/null; }
echo "large write `$(t bw) s | read `$(t br) s"
rm -rf `$d
"@ -replace "`r", ''
    foreach ($e in $engines) {
        Step "$e volume create named" $e @('volume', 'create', "$prefix-named") 1 60 | Out-Null
        $targets = @(
            @{ label = 'container scratch layer'; args = @() ; pre = 'mkdir -p /data; ' },
            @{ label = 'Windows folder mounted in'; args = @('-v', "${hostDir}:/data"); pre = '' },
            @{ label = 'named volume'; args = @('-v', "$prefix-named:/data"); pre = '' }
        )
        if ($e -eq 'wslc') {
            $vhd = Step 'wslc volume create vhd' 'wslc' @('volume', 'create', '--driver', 'vhd', '-o', 'SizeBytes=4294967296', "$prefix-vhd") 2 120
            if ($vhd.Code -eq 0) { $targets += @{ label = 'VHD volume'; args = @('-v', "$prefix-vhd:/data"); pre = '' } }
        }
        foreach ($t in $targets) {
            for ($round = 1; $round -le 3; $round++) {
                $arguments = @('run', '--rm', '--name', "$prefix-io") + $t.args + @('debian:stable-slim', 'bash', '-c', ($t.pre + $bench))
                Step "$e io | $($t.label) | round $round" $e $arguments 3 1200 | Out-Null
            }
        }
    }
}

if (Section 'net') {
    Say '## net: DNS, outbound HTTPS and a published port, from inside a container (run it once on and once off the VPN)'
    foreach ($e in $engines) {
        Step "$e dns+https" $e @('run', '--rm', 'debian:stable-slim', 'bash', '-c',
            'getent hosts mcr.microsoft.com > /dev/null && echo "DNS ok" || echo "DNS FAILED"; (exec 3<>/dev/tcp/mcr.microsoft.com/443) 2>/dev/null && echo "TCP 443 ok" || echo "TCP 443 FAILED"; cat /etc/resolv.conf | grep -c nameserver | sed "s/^/nameserver lines: /"') 4 120 | Out-Null
        Step "$e port" $e @('run', '-d', '--rm', '-p', '18090:80', '--name', "$prefix-web", 'nginx:stable') 1 300 | Out-Null
        $hit = WaitHttp 'http://localhost:18090/'
        Say ("      http://localhost:18090 answered: {0} after {1:N2} s" -f $hit.Ok, $hit.Seconds)
        $lan = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.PrefixOrigin -in 'Dhcp', 'Manual' -and $_.IPAddress -notlike '169.*' -and $_.IPAddress -notlike '127.*' } | Select-Object -First 1).IPAddress
        if ($lan) { $viaLan = WaitHttp "http://${lan}:18090/" 6; Say ("      the same port through this PC's LAN address answered: {0}" -f $viaLan.Ok) }
        Step "$e stop web" $e @('container', 'stop', "$prefix-web") 1 120 | Out-Null
    }
}

if (Section 'compat') {
    Say '## compat: the commands a Docker user reaches for. An exit code other than 0 is the finding.'
    foreach ($probe in @(
            @('compose', 'version'), @('compose', '--help'), @('network', 'ls'), @('network', 'create', "$prefix-net"), @('network', 'rm', "$prefix-net"),
            @('volume', 'ls'), @('system', 'df'), @('stats', '--no-stream'), @('login', '--help'), @('push', '--help'), @('buildx', 'version'),
            @('context', 'ls'), @('info'), @('image', 'save', '--help'), @('image', 'load', '--help'), @('run', '--help'))) {
        Step ("wslc " + ($probe -join ' ')) 'wslc' $probe 3 60 | Out-Null
    }
    Say ("DOCKER_HOST is {0}; docker named pipe present: {1}" -f $(if ($env:DOCKER_HOST) { 'set' } else { 'not set' }), (Test-Path '\\.\pipe\docker_engine'))
    Say ("wslc session folder exists: {0}" -f (Test-Path (Join-Path $env:LOCALAPPDATA 'wslc\sessions')))
}

Say ("results written to {0}" -f (Split-Path -Leaf $out))
Say 'Run again with -Cleanup to remove the lab images, containers and volumes.'
