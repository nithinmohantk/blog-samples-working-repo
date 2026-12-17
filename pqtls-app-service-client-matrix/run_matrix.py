#!/usr/bin/env python3
"""Runs every client in the matrix against the target through the handshake observer.

Usage: run_matrix.py <linux|windows|macos> <output directory> [dotnet probe directory]

The target host name is read from target.txt. It is pointed at the local observer through the hosts file (and
through --add-host for containers), so each client connects exactly as it would in production: same name,
same port, same SNI, its own default TLS settings. Host name and address never reach the output files.
"""
import json, os, platform, shutil, socket, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
KIND, OUT = sys.argv[1], os.path.abspath(sys.argv[2])
DOTNET_APP = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else ""
HOST = open(os.path.join(HERE, "target.txt")).read().strip().lower()
os.makedirs(OUT, exist_ok=True)
os.chmod(OUT, 0o777)
IP = socket.gethostbyname(HOST)
HOSTS = r"C:\Windows\System32\drivers\etc\hosts" if KIND == "windows" else "/etc/hosts"
C = os.path.join(HERE, "clients")


def mask(text):
    return text.replace(HOST, "<target>").replace(IP, "<address>")


def sh(command, timeout=240, env=None):
    try:
        done = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=timeout,
                              env={**os.environ, **(env or {})}, errors="replace")
        return done.returncode, (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "timed out"


def record(label, command, timeout=240, env=None, repeat=1):
    for _ in range(repeat):
        with open(os.path.join(OUT, "label.txt"), "w") as f:
            f.write(label)
        time.sleep(0.15)
        code, output = sh(command, timeout, env)
        time.sleep(0.35)
    lines = [l for l in mask(output).splitlines() if l.strip()]
    with open(os.path.join(OUT, "clients.jsonl"), "a") as f:
        f.write(json.dumps({"label": label, "exit": code, "output": lines[-14:]}) + "\n")
    print(f"{label}: exit {code}: {lines[-1][:110] if lines else ''}", flush=True)


# ---------------------------------------------------------------------------------------------------------
# Containers (Linux runner only): the images people actually deploy callers in.
# ---------------------------------------------------------------------------------------------------------
CURL = "curl -sS -o /dev/null -m 30 -w 'result: http %{http_code} over HTTP/%{http_version}\\n' https://$T/"
OPENSSL = "openssl version; echo | openssl s_client -connect $T:443 -servername $T -brief 2>&1 | grep -E 'Protocol|Ciphersuite|group|Temp Key|error|alert' "
APT = "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq curl openssl ca-certificates >/dev/null 2>&1; "
LIBSSL = "(ls /usr/lib/*/libssl.so.* /usr/lib/libssl.so.* /lib/libssl.so.* /usr/lib64/libssl.so.* 2>/dev/null | head -2 | tr '\\n' ' '; echo); "

CONTAINERS = []
for tag in ["8.0", "8.0-alpine", "8.0-noble", "8.0-azurelinux3.0", "9.0", "9.0-alpine", "9.0-noble", "10.0", "10.0-alpine",
            "10.0-azurelinux3.0", "10.0-noble-chiseled", "11.0", "11.0-alpine", "11.0-azurelinux3.0", "11.0-resolute-chiseled"]:
    probe = "/app/Probe.dll $T" if "chiseled" in tag else LIBSSL + "dotnet /app/Probe.dll $T"
    CONTAINERS.append((f"dotnet-runtime:{tag}", f"mcr.microsoft.com/dotnet/runtime:{tag}", probe, "chiseled" in tag))
for tag in ["3.9", "3.11", "3.12", "3.13", "3.14", "3.12-alpine", "3.14-alpine", "3.12-bookworm", "3.14-bookworm"]:
    CONTAINERS.append((f"python:{tag}", f"python:{tag}", "python /c/probe.py $T", False))
for tag in ["18", "20", "22", "24", "25", "26"]:
    CONTAINERS.append((f"node:{tag}", f"node:{tag}-slim", "node /c/probe.js $T", False))
for tag in ["8", "11", "17", "21", "25", "26", "27"]:
    CONTAINERS.append((f"java:{tag}", f"eclipse-temurin:{tag}-jdk", "mkdir /tmp/j && cp /c/Probe.java /tmp/j/ && cd /tmp/j && javac Probe.java 2>&1 | grep -v warning; java -cp /tmp/j Probe $T", False))
for tag in ["1.22", "1.23", "1.24", "1.25", "1.26", "1.27"]:
    CONTAINERS.append((f"go:{tag}", f"golang:{tag}", "mkdir /tmp/g && cp /c/probe.go /tmp/g/ && cd /tmp/g && go mod init probe >/dev/null 2>&1 && go run . $T", False))
for image in ["ubuntu:22.04", "ubuntu:24.04", "ubuntu:26.04", "debian:12", "debian:13"]:
    CONTAINERS.append((f"{image} curl", image, APT + "curl -V | head -1; " + CURL, False))
    CONTAINERS.append((f"{image} openssl", image, APT + OPENSSL, False))
for image in ["alpine:3.20", "alpine:3.22", "alpine:3.23"]:
    CONTAINERS.append((f"{image} curl", image, "apk add -q curl openssl >/dev/null 2>&1; curl -V | head -1; " + CURL, False))
    CONTAINERS.append((f"{image} openssl", image, "apk add -q curl openssl >/dev/null 2>&1; " + OPENSSL, False))
for image in ["amazonlinux:2023", "redhat/ubi9", "redhat/ubi10", "mcr.microsoft.com/azurelinux/base/core:3.0"]:
    CONTAINERS.append((f"{image.split('/')[-1] if 'azurelinux' not in image else 'azurelinux:3.0'} curl", image, "(tdnf install -y ca-certificates >/dev/null 2>&1 || true); curl -V | head -1; " + CURL, False))
CONTAINERS.append(("curlimages/curl:latest", "curlimages/curl:latest", "curl -V | head -1; " + CURL, False))
CONTAINERS.append(("powershell:latest (container)", "mcr.microsoft.com/powershell:latest", "pwsh -NoLogo -Command '$PSVersionTable.PSVersion.ToString(); $r = Invoke-WebRequest -Uri https://'$T'/ -SkipHttpErrorCheck; \"result: http $($r.StatusCode)\"'", False))

# Forced-group experiments with one OpenSSL 3.5+ client, to see what the front end accepts and prefers.
S_CLIENT = "echo | openssl s_client -connect $T:443 -servername $T -brief {} 2>&1 | grep -E 'Protocol|Ciphersuite|group|Temp Key|error|alert|fail' | head -6"
EXPERIMENTS = [
    ("x01 default groups", ""),
    ("x02 hybrid only: X25519MLKEM768", "-groups X25519MLKEM768"),
    ("x03 classical only: X25519", "-groups X25519"),
    ("x04 classical share first, hybrid also supported", "-groups X25519:X25519MLKEM768"),
    ("x05 hybrid share first, classical also supported", "-groups X25519MLKEM768:X25519"),
    ("x06 both key shares sent", "-groups '*X25519MLKEM768:*X25519'"),
    ("x07 secp256r1 only", "-groups secp256r1"),
    ("x08 secp384r1 only", "-groups secp384r1"),
    ("x09 secp521r1 only", "-groups secp521r1"),
    ("x10 x448 only", "-groups x448"),
    ("x11 ffdhe2048 only", "-groups ffdhe2048"),
    ("x12 SecP256r1MLKEM768 only", "-groups SecP256r1MLKEM768"),
    ("x13 SecP384r1MLKEM1024 only", "-groups SecP384r1MLKEM1024"),
    ("x14 pure MLKEM768 only", "-groups MLKEM768"),
    ("x15 secp256r1 share first, hybrid also supported", "-groups secp256r1:X25519MLKEM768"),
    ("x16 TLS 1.2 only", "-tls1_2"),
    ("x18 TLS 1.3, AES-128-GCM suite, hybrid", "-ciphersuites TLS_AES_128_GCM_SHA256 -groups X25519MLKEM768"),
    ("x19 TLS 1.3, ChaCha20 suite, hybrid", "-ciphersuites TLS_CHACHA20_POLY1305_SHA256 -groups X25519MLKEM768"),
]
OPENSSL_CONF_RUNS = [
    ("c01 dotnet 11, default OpenSSL configuration", "mcr.microsoft.com/dotnet/runtime:11.0", "", "dotnet /app/Probe.dll $T"),
    ("c02 dotnet 11, OPENSSL_CONF requires the hybrid group", "mcr.microsoft.com/dotnet/runtime:11.0", "-e OPENSSL_CONF=/c/require-hybrid.cnf", "dotnet /app/Probe.dll $T"),
    ("c03 dotnet 11, OPENSSL_CONF classical groups only", "mcr.microsoft.com/dotnet/runtime:11.0", "-e OPENSSL_CONF=/c/classical-only.cnf", "dotnet /app/Probe.dll $T"),
    ("c04 dotnet 8 (noble, OpenSSL 3.0), OPENSSL_CONF requires the hybrid group", "mcr.microsoft.com/dotnet/runtime:8.0-noble", "-e OPENSSL_CONF=/c/require-hybrid.cnf", "dotnet /app/Probe.dll $T"),
    ("c05 python 3.14, OPENSSL_CONF requires the hybrid group", "python:3.14", "-e OPENSSL_CONF=/c/require-hybrid.cnf", "python /c/probe.py $T"),
]


def linux():
    code, bridge = sh("docker network inspect bridge -f '{{(index .IPAM.Config 0).Gateway}}'")
    base = f"docker run --rm --add-host {HOST}:{bridge} -e T={HOST} -v {C}:/c:ro -v {DOTNET_APP}:/app:ro"
    pulled = {}

    def run(label, image, command, extra="", no_shell=False, repeat=1):
        if image not in pulled:
            pulled[image] = sh(f"docker pull -q {image}", 600)[0] == 0
        if not pulled[image]:
            with open(os.path.join(OUT, "clients.jsonl"), "a") as f:
                f.write(json.dumps({"label": label, "exit": -1, "output": ["image not available"]}) + "\n")
            print(f"{label}: image not available", flush=True)
            return
        if no_shell:
            record(label, f"{base} {extra} --entrypoint dotnet {image} {command.replace('$T', HOST)}", repeat=repeat)
        else:
            record(label, f"{base} {extra} {image} sh -c \"{command.replace(chr(34), chr(92) + chr(34)).replace('$', chr(92) + '$')}\"", repeat=repeat)

    for label, image, command, no_shell in CONTAINERS:
        run(label, image, command, no_shell=no_shell)
    tool = "debian:13"
    sh(f"docker rm -f pqtool; docker run -d --name pqtool --add-host {HOST}:{bridge} -e T={HOST} {tool} sleep 3600")
    sh("docker exec pqtool sh -c 'apt-get update -qq && apt-get install -y -qq openssl ca-certificates' ", 600)
    record("x00 tool version", "docker exec pqtool openssl version")
    for label, options in EXPERIMENTS:
        record(label, f"docker exec pqtool sh -c \"{S_CLIENT.format(options).replace('$', chr(92) + '$')}\"")
    for round_number in range(4):
        for label, options in [("t1 timing, hybrid X25519MLKEM768", "-groups X25519MLKEM768"), ("t2 timing, classical X25519", "-groups X25519"),
                               ("t3 timing, classical share first", "-groups X25519:X25519MLKEM768")]:
            record(label, f"docker exec pqtool sh -c \"{S_CLIENT.format(options).replace('$', chr(92) + '$')}\"", repeat=10)
    sh("docker rm -f pqtool")
    # What the application behind the front end is told about the session (meaningful for the App Service target).
    sh("docker rm -f pqtool; docker run -d --name pqtool --add-host " + f"{HOST}:{bridge} -e T={HOST} {tool} sleep 600")
    sh("docker exec pqtool sh -c 'apt-get update -qq && apt-get install -y -qq curl ca-certificates'", 600)
    for label, options in [("d1 app view, hybrid handshake", "--curves X25519MLKEM768"), ("d2 app view, classical handshake", "--curves X25519"), ("d3 app view, TLS 1.2", "--tls-max 1.2")]:
        record(label, f"docker exec pqtool sh -c \"curl -s -m 30 {options} https://\\$T/tls | head -c 1200 | grep headerNames || echo 'result: no /tls endpoint on this target'\"")
    sh("docker rm -f pqtool")
    for label, image, extra, command in OPENSSL_CONF_RUNS:
        run(label, image, command, extra=extra)
    # The runner itself.
    record("runner curl", "curl -V | head -1; " + CURL.replace("$T", HOST))
    record("runner openssl", OPENSSL.replace("$T", HOST))


def native():
    q = '"' if KIND == "windows" else "'"
    dotnet = f"dotnet --roll-forward {{}} {q}{os.path.join(DOTNET_APP, 'Probe.dll')}{q} {HOST}"
    record("dotnet 8", dotnet.format("LatestMinor"))
    record("dotnet latest installed", dotnet.format("LatestMajor"))
    record("python", f"python {q}{os.path.join(C, 'probe.py')}{q} {HOST}")
    record("node", f"node {q}{os.path.join(C, 'probe.js')}{q} {HOST}")
    work = os.path.join(OUT, "java"); os.makedirs(work, exist_ok=True)
    shutil.copy(os.path.join(C, "Probe.java"), work)
    gowork = os.path.join(OUT, "gowork"); os.makedirs(gowork, exist_ok=True)
    shutil.copy(os.path.join(C, "probe.go"), gowork)
    record("go", f"cd {q}{gowork}{q} && go mod init probe && go run . {HOST}")
    record("java", f"cd {q}{work}{q} && javac Probe.java && java -cp . Probe {HOST}")
    if KIND == "macos":
        record("system curl", "/usr/bin/curl -V | head -1; /usr/bin/curl -sS -o /dev/null -m 30 -w 'result: http %{http_code} over HTTP/%{http_version}\\n' https://" + HOST + "/")
        record("swift URLSession", f"swift {q}{os.path.join(C, 'probe.swift')}{q} {HOST}", timeout=300)
    else:
        ps = "powershell -NoProfile -Command"
        web = f"\"$ProgressPreference='SilentlyContinue'; try {{ $r = Invoke-WebRequest -UseBasicParsing -Uri https://{HOST}/; 'result: http ' + $r.StatusCode }} catch {{ 'result: ' + $_.Exception.Message }}\""
        fx = "\"(Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\NET Framework Setup\\NDP\\v4\\Full').Release\""
        record("os", f"{ps} \"(Get-CimInstance Win32_OperatingSystem).Caption + ' build ' + [Environment]::OSVersion.Version.Build\"")
        record("curl.exe (Schannel)", f"curl.exe -V & curl.exe -sS -o NUL -m 30 -w \"result: http %{{http_code}} over HTTP/%{{http_version}}\\n\" https://{HOST}/")
        record("Windows PowerShell 5.1 (.NET Framework)", f"{ps} {fx} & {ps} {web}")
        record("PowerShell 7", f"pwsh -NoProfile -Command {web}")
        record("schannel curves before", f"{ps} \"(Get-TlsEccCurve) -join ', '\"")
        key = "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Cryptography\\Configuration\\SSL\\00010002"
        record("schannel curve policy on this runner", f"{ps} \"$v = (Get-ItemProperty -Path '{key}' -ErrorAction SilentlyContinue).EccCurves; if ($v) {{ 'result: policy EccCurves = ' + ($v -join ', ') }} else {{ 'result: no EccCurves policy value' }}\"")
        record("schannel set curve order", f"{ps} \"New-Item -Path '{key}' -Force | Out-Null; Set-ItemProperty -Path '{key}' -Name EccCurves -Type MultiString -Value 'X25519MLKEM768','curve25519','NistP256','NistP384'; 'result: ' + ((Get-TlsEccCurve) -join ', ')\"")
        record("after enabling: curl.exe (Schannel)", f"curl.exe -sS -o NUL -m 30 -w \"result: http %{{http_code}} over HTTP/%{{http_version}}\\n\" https://{HOST}/")
        record("after enabling: Windows PowerShell 5.1", f"{ps} {web}")
        record("after enabling: dotnet latest installed", dotnet.format("LatestMajor"))


def main():
    with open(os.path.join(OUT, "host.txt"), "w") as f:
        f.write(HOST)
    original = open(HOSTS).read()
    listen = "0.0.0.0" if KIND == "linux" else "127.0.0.1"
    observer = subprocess.Popen([sys.executable, os.path.join(HERE, "observer.py"), IP, OUT, "443", "443", listen])
    try:
        for _ in range(50):
            if os.path.exists(os.path.join(OUT, "observer.ready")):
                break
            time.sleep(0.2)
        else:
            sys.exit("observer did not start")
        with open(HOSTS, "a") as f:
            f.write(f"\n127.0.0.1 {HOST}\n" + ("" if KIND == "linux" else f"::1 {HOST}\n"))
        with open(os.path.join(OUT, "clients.jsonl"), "a") as f:
            f.write(json.dumps({"label": "(runner)", "exit": 0, "output": [f"{platform.system()} {platform.release()} {platform.machine()}"]}) + "\n")
        linux() if KIND == "linux" else native()
        time.sleep(2)
    finally:
        observer.terminate()
        with open(HOSTS, "w") as f:
            f.write(original)
        for name in ("host.txt", "label.txt", "observer.ready"):
            try: os.remove(os.path.join(OUT, name))
            except OSError: pass
        shutil.rmtree(os.path.join(OUT, "java"), ignore_errors=True)
        shutil.rmtree(os.path.join(OUT, "gowork"), ignore_errors=True)


if __name__ == "__main__":
    main()
