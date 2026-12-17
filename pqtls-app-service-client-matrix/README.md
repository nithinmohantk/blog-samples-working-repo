# Post-quantum TLS on Azure App Service: client matrix

Sample for the article [Post-Quantum TLS on Azure App Service and Functions: Which Clients Get X25519MLKEM768, Tested](https://www.dataa.dev/2026/12/14/post-quantum-tls-azure-app-service-functions-which-clients-get-x25519mlkem768-tested/).

It answers two questions with evidence from the wire: which clients negotiate the hybrid group `X25519MLKEM768`
with an App Service front end, and what the others end up with.

## How it works

`observer.py` is a pass-through TCP relay. It never terminates TLS and holds no keys. It forwards bytes unchanged and
parses the clear-text start of each handshake: the groups a client offers, the key shares it sends, the size of the
ClientHello, any HelloRetryRequest, and the group in the final ServerHello.

`run_matrix.py` points the target host name at the relay (hosts file, and `--add-host` for containers), then runs
each client with its own default TLS settings. Host name and address are never written to the result files.

| Path | Purpose |
|---|---|
| `observer.py` | Handshake-observing relay |
| `run_matrix.py` | Client matrix: containers on Linux, native stacks on Windows and macOS |
| `summarize.py` | Joins client output with the relay's observations into a table |
| `clients/` | Probes for .NET, Python, Node.js, Java, Go and Swift; two OpenSSL configuration files |
| `app/` | The small .NET 11 app deployed behind the front end (`/tls` lists what the app is told) |
| `lab.sh` | Azure Cloud Shell script: create one Linux B1 app, show settings, tear down |
| `target.txt` | Host name to test. On `main` this is a public endpoint known to support the hybrid group |
| `results/` | Result tables for the App Service app and for the control endpoint |

## Run it

The workflow `.github/workflows/pqtls-app-service-client-matrix.yml` runs the matrix on Linux, Windows Server 2022
and 2025, and macOS 15 and 26 runners. To test your own app, put its host name in `target.txt` on a branch named
`run/pqtls-<anything>` and push.

Locally on Linux with Docker and the .NET SDK:

```bash
dotnet publish clients/dotnet -c Release -o /tmp/probe
sudo -E env "PATH=$PATH" python3 run_matrix.py linux ./out/linux /tmp/probe
python3 summarize.py ./out
```

The script edits the hosts file for the duration of the run and restores it.

## Results (17 December 2026)

One .NET 11 app on a Linux Basic B1 plan in Sweden Central, default TLS settings, existed for 41 minutes.
Client versions are in the result tables. Run: https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/50159551112

- 99 client configurations: 50 negotiated `X25519MLKEM768` in one round trip, 14 a NIST curve in one round trip,
  31 were sent a HelloRetryRequest and completed on a NIST curve, 4 used TLS 1.2.
- The front end accepted `X25519MLKEM768`, `secp256r1`, `secp384r1` and `secp521r1`. `X25519` alone, `x448`,
  `ffdhe2048`, the other ML-KEM hybrids and pure ML-KEM were refused with alert 70.
- A client that supports the hybrid group but sends another key share is retried onto the hybrid group.
- Median time from first ClientHello to final ServerHello from a runner about 134 ms away: 134.7 ms without a
  retry (n=90, hybrid), 270.5 ms with a retry onto secp521r1 (n=41).
- .NET follows the TLS library of the image: hybrid on Alpine 3.24 and Ubuntu 26.04 images for .NET 8 to 11,
  classical with a retry on Debian 12, Ubuntu 24.04 and Azure Linux 3.0.
- The app receives `X-Forwarded-TlsVersion` and nothing that names the key exchange group.
- An OpenSSL configuration file with `Groups = X25519MLKEM768` made .NET 11 and Python 3.14 offer only the hybrid
  group. On OpenSSL 3.0 the same file had no effect and the connection still succeeded classically.

## Limits

One app, one region, one day of a rollout that is described as progressive. Azure Functions, Windows App Service
plans, App Service Environment and custom domains were not tested separately. The Windows runners carry a curve
order policy (NistP384, NistP256) that is not the Windows default, and desktop Windows was not tested.
`amazonlinux:2023` and `ubi9` results reflect those distributions' default group configuration.
