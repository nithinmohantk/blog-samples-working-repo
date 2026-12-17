#!/usr/bin/env python3
"""Joins what each client printed with what the observer saw on the wire. Usage: summarize.py <results dir>"""
import json, os, statistics, sys

root = sys.argv[1]
PQ = ("MLKEM", "Kyber")


def load(path):
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()] if os.path.exists(path) else []


for name in sorted(os.listdir(root)):
    folder = os.path.join(root, name)
    if not os.path.isdir(folder):
        continue
    clients, seen = load(os.path.join(folder, "clients.jsonl")), {}
    for row in load(os.path.join(folder, "observed.jsonl")):
        seen.setdefault(row["label"], []).append(row)
    print(f"## {name}\n")
    print("| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |")
    print("|---|---|---|---|---|---|---|---|---|")
    timed = set()
    for client in clients:
        rows = [r for r in seen.get(client["label"], []) if r["client_hellos"]]
        said = next((l for l in reversed(client["output"]) if "result" in l or "error" in l.lower()), client["output"][-1] if client["output"] else "")
        version = next((l for l in client["output"] if "result" not in l and "libssl" not in l and not l.startswith("go: ")), "")[:70] if len(client["output"]) > 1 else ""
        if not rows:
            print(f"| {client['label']} | {version} | - | - | - | - | - | - | {said[:90]} |")
            continue
        if client["label"][:1] == "t" and client["label"][1:2].isdigit():
            if client["label"] in timed:
                continue
            timed.add(client["label"])
            first = [r["server"][0]["at_ms"] - r["client_hellos"][0]["at_ms"] for r in rows if r["server"]]
            final = [r["server"][-1]["at_ms"] - r["client_hellos"][0]["at_ms"] for r in rows if r["server"]]
            flight = [r["client_second_flight_ms"] - r["client_hellos"][0]["at_ms"] for r in rows if "client_second_flight_ms" in r]
            groups = sorted({r["server"][-1].get("group", "?") for r in rows if r["server"]})
            retries = sum(1 for r in rows if any(s["retry_request"] for s in r["server"]))
            med = lambda v: f"{statistics.median(v):.1f}" if v else "-"
            print(f"| {client['label']} | | n={len(rows)} | hello bytes {rows[0]['client_hellos'][0]['bytes']} | first server reply median {med(first)} ms | {', '.join(groups)} | {retries} | final ServerHello median {med(final)} ms | client second flight median {med(flight)} ms |")
            continue
        row = rows[0]
        hello = row["client_hellos"][0]
        offered = [g for g in hello.get("groups", []) if any(p in g for p in PQ)]
        shares = ", ".join(f"{s['group']} ({s['bytes']})" for s in hello["key_shares"]) or "none"
        server = row["server"][-1] if row["server"] else {}
        chose = server.get("group") or row.get("tls12_curve") or "-"
        retry = "yes" if any(s["retry_request"] for s in row["server"]) else "no"
        hellos = "+".join(str(h["bytes"]) for h in row["client_hellos"])
        print(f"| {client['label']} | {version} | {', '.join(offered) or 'none'} | {shares} | {hellos} | {chose} | {retry} | {server.get('version', '-')} | {said[:90]} |")
    print()
