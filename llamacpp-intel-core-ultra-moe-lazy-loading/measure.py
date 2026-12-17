#!/usr/bin/env python3
"""Runs one command and samples its memory and disk reads from /proc while it runs (Linux).

Usage: measure.py <label> <output dir> <timeout seconds> -- <command...>
Writes <label>.json (peaks and totals), <label>.log (full output) and <label>-samples.tsv.
"""
import json, os, subprocess, sys, time

label, out, timeout = sys.argv[1], sys.argv[2], int(sys.argv[3])
command = sys.argv[sys.argv.index("--") + 1:]
os.makedirs(out, exist_ok=True)


def status(pid):
    values = {}
    try:
        for line in open(f"/proc/{pid}/status"):
            key, _, rest = line.partition(":")
            if key in ("VmRSS", "RssAnon", "RssFile", "VmSwap"):
                values[key] = int(rest.split()[0]) // 1024          # MiB
        for line in open(f"/proc/{pid}/io"):
            key, _, rest = line.partition(":")
            if key == "read_bytes":
                values["read_mib"] = int(rest) // (1024 * 1024)
        values["majflt"] = int(open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[9])
    except (OSError, ValueError, IndexError):
        pass
    return values


def meminfo(key):
    for line in open("/proc/meminfo"):
        if line.startswith(key + ":"):
            return int(line.split()[1]) // 1024
    return -1


started = time.time()
log = open(os.path.join(out, f"{label}.log"), "w")
process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
peak, last, samples, timed_out = {}, {}, [], False
while process.poll() is None:
    now = status(process.pid)
    if now:
        last = now
        for key, value in now.items():
            peak[key] = max(peak.get(key, 0), value)
        samples.append((round(time.time() - started, 1), now.get("VmRSS", 0), now.get("RssAnon", 0), now.get("RssFile", 0),
                        now.get("read_mib", 0), now.get("majflt", 0), meminfo("MemAvailable"), meminfo("Cached")))
    if time.time() - started > timeout:
        process.kill(); timed_out = True
        break
    time.sleep(1.0)
process.wait()
log.close()
with open(os.path.join(out, f"{label}-samples.tsv"), "w") as f:
    f.write("seconds\trss_mib\tanon_mib\tfile_mib\tread_mib\tmajor_faults\tmem_available_mib\tpage_cache_mib\n")
    for row in samples[:: max(1, len(samples) // 400)]:
        f.write("\t".join(str(v) for v in row) + "\n")
summary = {"label": label, "exit": process.returncode, "timed_out": timed_out, "seconds": round(time.time() - started, 1),
           "peak_rss_mib": peak.get("VmRSS"), "peak_anon_mib": peak.get("RssAnon"), "peak_file_mib": peak.get("RssFile"),
           "final_rss_mib": last.get("VmRSS"), "final_anon_mib": last.get("RssAnon"), "final_file_mib": last.get("RssFile"),
           "read_from_disk_mib": last.get("read_mib"), "major_faults": last.get("majflt"), "swap_mib": peak.get("VmSwap"),
           "mem_total_mib": meminfo("MemTotal")}
json.dump(summary, open(os.path.join(out, f"{label}.json"), "w"), indent=1)
print(json.dumps(summary))
