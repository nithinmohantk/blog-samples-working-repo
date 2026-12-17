## macos-15

| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |
|---|---|---|---|---|---|---|---|---|
| (runner) |  | - | - | - | - | - | - | Darwin 24.6.0 arm64 |
| dotnet 8 | dotnet 8.0.34 | Darwin 24.6.0 Darwin Kernel Version 24.6.0: Sun Oct 11 | none | none | 173 | secp256r1 | no | TLS 1.2 | result: HttpClient HTTP/1.1 status 200 |
| dotnet latest installed | dotnet 11.0.1 | macOS 15.8.3 | Arm64 | none | none | 173 | secp256r1 | no | TLS 1.2 | result: HttpClient HTTP/1.1 status 200 |
| python | python 3.14.10 | OpenSSL 3.5.9 29 Sep 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1520 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| node | node v24.23.0 | OpenSSL 3.5.9 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1590 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| go | go go1.27.5 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1576 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_128_GCM_SHA256 |
| java | java 25.0.5.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1597 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| system curl | curl 8.7.1 (x86_64-apple-darwin24.0) libcurl/8.7.1 (SecureTransport) L | none | x25519 (32) | 323 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| swift URLSession | swift URLSession | macOS Version 15.8.3 (Build 24H241) | - | - | - | - | - | - | result: http 200 |

## macos-26

| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |
|---|---|---|---|---|---|---|---|---|
| (runner) |  | - | - | - | - | - | - | Darwin 25.6.0 arm64 |
| dotnet 8 | dotnet 8.0.34 | Darwin 25.6.0 Darwin Kernel Version 25.6.0: Mon Oct 12 | none | none | 173 | secp256r1 | no | TLS 1.2 | result: HttpClient HTTP/1.1 status 200 |
| dotnet latest installed | dotnet 11.0.1 | macOS 26.7.3 | Arm64 | none | none | 173 | secp256r1 | no | TLS 1.2 | result: HttpClient HTTP/1.1 status 200 |
| python | python 3.14.10 | OpenSSL 3.5.9 29 Sep 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1520 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| node | node v24.23.0 | OpenSSL 3.5.9 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1590 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| go | go go1.27.5 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1576 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_128_GCM_SHA256 |
| java | java 25.0.5.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1597 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| system curl | curl 8.7.1 (x86_64-apple-darwin25.0) libcurl/8.7.1 (SecureTransport) L | none | x25519 (32) | 323 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| swift URLSession | swift URLSession | macOS Version 26.7.3 (Build 25G342) | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1536 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 |

## ubuntu-24.04

| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |
|---|---|---|---|---|---|---|---|---|
| (runner) |  | - | - | - | - | - | - | Linux 7.0.0-1020-azure x86_64 |
| dotnet-runtime:8.0 | dotnet 8.0.34 | Debian GNU/Linux 12 (bookworm) | X64 | none | x25519 (32) | 290 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:8.0-alpine | dotnet 8.0.34 | Alpine Linux v3.24 | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1517 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:8.0-noble | dotnet 8.0.34 | Ubuntu 24.04.5 LTS | X64 | none | x25519 (32) | 286 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:8.0-azurelinux3.0 | dotnet 8.0.34 | Microsoft Azure Linux 3.0 | X64 | none | x25519 (32) | 286 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:9.0 | dotnet 9.0.23 | Debian GNU/Linux 12 (bookworm) | X64 | none | x25519 (32) | 290 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:9.0-alpine | dotnet 9.0.23 | Alpine Linux v3.24 | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1517 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:9.0-noble | dotnet 9.0.23 | Ubuntu 24.04.5 LTS | X64 | none | x25519 (32) | 286 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:10.0 | dotnet 10.0.16 | Ubuntu 24.04.5 LTS | X64 | none | x25519 (32) | 286 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:10.0-alpine | dotnet 10.0.16 | Alpine Linux v3.24 | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1517 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:10.0-azurelinux3.0 | dotnet 10.0.16 | Microsoft Azure Linux 3.0 | X64 | none | x25519 (32) | 286 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:10.0-noble-chiseled | dotnet 10.0.16 | Ubuntu 24.04.5 LTS | X64 | none | x25519 (32) | 286 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:11.0 | dotnet 11.0.1 | Ubuntu 26.04.1 LTS | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1526 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:11.0-alpine | dotnet 11.0.1 | Alpine Linux v3.24 | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1517 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:11.0-azurelinux3.0 | dotnet 11.0.1 | Microsoft Azure Linux 3.0 | X64 | none | x25519 (32) | 286 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:11.0-resolute-chiseled | dotnet 11.0.1 | Ubuntu 26.04.1 LTS | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1526 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| python:3.9 | python 3.9.25 | OpenSSL 3.5.1 1 Jul 2025 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1555 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.11 | python 3.11.18 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1529 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.12 | python 3.12.16 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1529 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.13 | python 3.13.18 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1529 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.14 | python 3.14.11 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1529 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.12-alpine | python 3.12.16 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1520 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.14-alpine | python 3.14.11 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1520 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.12-bookworm | python 3.12.16 | OpenSSL 3.0.22 25 Aug 2026 | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.14-bookworm | python 3.14.11 | OpenSSL 3.0.22 25 Aug 2026 | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| node:18 | node v18.20.8 | OpenSSL 3.0.16 | none | x25519 (32) | 371 | x25519 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"ECDH","name":"X25519","size":25 |
| node:20 | node v20.20.2 | OpenSSL 3.0.19 | none | x25519 (32) | 371 | x25519 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"ECDH","name":"X25519","size":25 |
| node:22 | node v22.24.0 | OpenSSL 3.5.10 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1590 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {} |
| node:24 | node v24.24.0 | OpenSSL 3.5.10 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1590 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| node:25 | node v25.9.0 | OpenSSL 3.5.5 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1590 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {} |
| node:26 | node v26.15.1 | OpenSSL 3.5.10 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1590 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| java:8 | java 1.8.0_514 | Temurin | none | secp256r1 (65) | 380 | secp256r1 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:11 | java 11.0.33.1 | Eclipse Adoptium | none | x25519 (32) | 363 | x25519 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:17 | java 17.0.21.1 | Eclipse Adoptium | none | x25519 (32), secp256r1 (65) | 444 | x25519 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:21 | java 21.0.13.1 | Eclipse Adoptium | none | x25519 (32), secp256r1 (65) | 444 | x25519 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:25 | java 25.0.5.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1597 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:26 | java 26.0.2.1 | Eclipse Adoptium | none | x25519 (32), secp256r1 (65) | 444 | x25519 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:27 | java 27.0.1.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1600 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| go:1.22 | go go1.22.12 | none | x25519 (32) | 255 | x25519 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_128_GCM_SHA256 |
| go:1.23 | go go1.23.12 | X25519Kyber768Draft00 | X25519Kyber768Draft00 (1216), x25519 (32) | 1475 | X25519Kyber768Draft00 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_128_GCM_SHA256 |
| go:1.24 | go go1.24.13 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1475 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_128_GCM_SHA256 |
| go:1.25 | go go1.25.14 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1501 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_128_GCM_SHA256 |
| go:1.26 | go go1.26.12 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1570 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_128_GCM_SHA256 |
| go:1.27 | go go1.27.5 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1576 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_128_GCM_SHA256 |
| ubuntu:22.04 curl | curl 7.81.0 (x86_64-pc-linux-gnu) libcurl/7.81.0 OpenSSL/3.0.2 zlib/1. | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| ubuntu:22.04 openssl | OpenSSL 3.0.2 15 Mar 2022 (Library: OpenSSL 3.0.2 15 Mar 2022) | none | x25519 (32) | 315 | x25519 | no | TLS 1.3 | Server Temp Key: X25519, 253 bits |
| ubuntu:24.04 curl | curl 8.5.0 (x86_64-pc-linux-gnu) libcurl/8.5.0 OpenSSL/3.0.13 zlib/1.3 | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| ubuntu:24.04 openssl | OpenSSL 3.0.13 30 Jan 2024 (Library: OpenSSL 3.0.13 30 Jan 2024) | none | x25519 (32) | 315 | x25519 | no | TLS 1.3 | Server Temp Key: X25519, 253 bits |
| ubuntu:26.04 curl | curl 8.18.0 (x86_64-pc-linux-gnu) libcurl/8.18.0 OpenSSL/3.5.5 zlib/1. | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1573 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| ubuntu:26.04 openssl | OpenSSL 3.5.5 27 Jan 2026 (Library: OpenSSL 3.5.5 27 Jan 2026) | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1555 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| debian:12 curl | curl 7.88.1 (x86_64-pc-linux-gnu) libcurl/7.88.1 OpenSSL/3.0.22 zlib/1 | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| debian:12 openssl | OpenSSL 3.0.22 25 Aug 2026 (Library: OpenSSL 3.0.22 25 Aug 2026) | none | x25519 (32) | 319 | x25519 | no | TLS 1.3 | Server Temp Key: X25519, 253 bits |
| debian:13 curl | curl 8.14.1 (x86_64-pc-linux-gnu) libcurl/8.14.1 OpenSSL/3.5.10 zlib/1 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1573 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| debian:13 openssl | OpenSSL 3.5.10 1 Dec 2026 (Library: OpenSSL 3.5.10 1 Dec 2026) | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1555 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| alpine:3.20 curl | curl 8.14.1 (x86_64-alpine-linux-musl) libcurl/8.14.1 OpenSSL/3.3.7 zl | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| alpine:3.20 openssl | OpenSSL 3.3.7 7 Apr 2026 (Library: OpenSSL 3.3.7 7 Apr 2026) | none | x25519 (32) | 321 | x25519 | no | TLS 1.3 | Server Temp Key: X25519, 253 bits |
| alpine:3.22 curl | curl 8.14.1 (x86_64-alpine-linux-musl) libcurl/8.14.1 OpenSSL/3.5.10 z | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1564 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| alpine:3.22 openssl | OpenSSL 3.5.10 1 Dec 2026 (Library: OpenSSL 3.5.10 1 Dec 2026) | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1546 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| alpine:3.23 curl | curl 8.23.0 (x86_64-alpine-linux-musl) libcurl/8.23.0 OpenSSL/3.5.10 z | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1564 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| alpine:3.23 openssl | OpenSSL 3.5.10 1 Dec 2026 (Library: OpenSSL 3.5.10 1 Dec 2026) | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1546 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| amazonlinux:2023 curl | curl 8.21.0 (x86_64-amazon-linux-gnu) libcurl/8.21.0 OpenSSL/3.5.8 zli | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| ubi9 curl | curl 7.76.1 (x86_64-koji-linux-gnu) libcurl/7.76.1 OpenSSL/3.5.10 zlib | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| ubi10 curl | curl 8.12.1 (x86_64-koji-linux-gnu) libcurl/8.12.1 OpenSSL/3.5.10 zlib | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), x25519 (32) | 1561 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| azurelinux:3.0 curl | curl 8.11.1 (x86_64-pc-linux-gnu) libcurl/8.11.1 OpenSSL/3.3.7 zlib/1. | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| curlimages/curl:latest | curl 8.24.0 (x86_64-pc-linux-musl) libcurl/8.24.0 OpenSSL/3.5.10 zlib/ | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1564 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| powershell:latest (container) | 7.4.2 | none | x25519 (32) | 324 | x25519 | no | TLS 1.3 | result: http 200 |
| x00 tool version |  | - | - | - | - | - | - | OpenSSL 3.5.10 1 Dec 2026 (Library: OpenSSL 3.5.10 1 Dec 2026) |
| x01 default groups | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1555 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x02 hybrid only: X25519MLKEM768 | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1497 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x03 classical only: X25519 | Protocol version: TLSv1.3 | none | x25519 (32) | 321 | x25519 | no | TLS 1.3 | Peer Temp Key: X25519, 253 bits |
| x04 classical share first, hybrid also supported | Protocol version: TLSv1.3 | X25519MLKEM768 | x25519 (32) | 323+1507 | X25519MLKEM768 | yes | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x05 hybrid share first, classical also supported | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1507 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x06 both key shares sent | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1543 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x07 secp256r1 only | Protocol version: TLSv1.3 | none | secp256r1 (65) | 354 | secp256r1 | no | TLS 1.3 | Peer Temp Key: ECDH, prime256v1, 256 bits |
| x08 secp384r1 only | Protocol version: TLSv1.3 | none | secp384r1 (97) | 386 | secp384r1 | no | TLS 1.3 | Peer Temp Key: ECDH, secp384r1, 384 bits |
| x09 secp521r1 only | Protocol version: TLSv1.3 | none | secp521r1 (133) | 422 | secp521r1 | no | TLS 1.3 | Peer Temp Key: ECDH, secp521r1, 521 bits |
| x10 x448 only |  | none | x448 (56) | 345 | - | no | - | 8087EA3FA77F0000:error:0A000410:SSL routines:ssl3_read_bytes:ssl/tls alert handshake failu |
| x11 ffdhe2048 only |  | none | ffdhe2048 (256) | 537 | - | no | - | 803792A52A7F0000:error:0A000410:SSL routines:ssl3_read_bytes:ssl/tls alert handshake failu |
| x12 SecP256r1MLKEM768 only |  | SecP256r1MLKEM768 | SecP256r1MLKEM768 (1249) | 1530 | - | no | - | 80276182B87F0000:error:0A000410:SSL routines:ssl3_read_bytes:ssl/tls alert handshake failu |
| x13 SecP384r1MLKEM1024 only |  | SecP384r1MLKEM1024 | SecP384r1MLKEM1024 (1665) | 1946 | - | no | - | 80C713CDA77F0000:error:0A000410:SSL routines:ssl3_read_bytes:ssl/tls alert handshake failu |
| x14 pure MLKEM768 only |  | MLKEM768 | MLKEM768 (1184) | 1465 | - | no | - | 80978AB6077F0000:error:0A000410:SSL routines:ssl3_read_bytes:ssl/tls alert handshake failu |
| x15 secp256r1 share first, hybrid also supported | Protocol version: TLSv1.3 | X25519MLKEM768 | secp256r1 (65) | 356+1507 | X25519MLKEM768 | yes | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x16 TLS 1.2 only | Protocol version: TLSv1.2 | none | none | 213 | x25519 | no | TLS 1.2 | Peer Temp Key: X25519, 253 bits |
| x18 TLS 1.3, AES-128-GCM suite, hybrid | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1493 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x19 TLS 1.3, ChaCha20 suite, hybrid | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1493 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| t1 timing, hybrid X25519MLKEM768 | | n=40 | hello bytes 1497 | first server reply median 3.3 ms | X25519MLKEM768 | 0 | final ServerHello median 3.3 ms | client second flight median 5.0 ms |
| t2 timing, classical X25519 | | n=40 | hello bytes 321 | first server reply median 3.5 ms | x25519 | 0 | final ServerHello median 3.5 ms | client second flight median 5.1 ms |
| t3 timing, classical share first | | n=40 | hello bytes 323 | first server reply median 2.9 ms | X25519MLKEM768 | 40 | final ServerHello median 5.6 ms | client second flight median 3.2 ms |
| d1 app view, hybrid handshake |  | X25519MLKEM768 | X25519MLKEM768 (1216) | 1515 | X25519MLKEM768 | no | TLS 1.3 | result: no /tls endpoint on this target |
| d2 app view, classical handshake |  | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: no /tls endpoint on this target |
| d3 app view, TLS 1.2 |  | none | none | 227 | x25519 | no | TLS 1.2 | result: no /tls endpoint on this target |
| c01 dotnet 11, default OpenSSL configuration | dotnet 11.0.1 | Ubuntu 26.04.1 LTS | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1526 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| c02 dotnet 11, OPENSSL_CONF requires the hybrid group | dotnet 11.0.1 | Ubuntu 26.04.1 LTS | X64 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1468 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| c03 dotnet 11, OPENSSL_CONF classical groups only | dotnet 11.0.1 | Ubuntu 26.04.1 LTS | X64 | none | x25519 (32) | 296 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| c04 dotnet 8 (noble, OpenSSL 3.0), OPENSSL_CONF requires the hybrid group | dotnet 8.0.34 | Ubuntu 24.04.5 LTS | X64 | none | x25519 (32) | 286 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| c05 python 3.14, OPENSSL_CONF requires the hybrid group | python 3.14.11 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1471 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| runner curl | curl 8.5.0 (x86_64-pc-linux-gnu) libcurl/8.5.0 OpenSSL/3.0.13 zlib/1.3 | none | x25519 (32) | 512 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/2 |
| runner openssl | OpenSSL 3.0.13 30 Jan 2024 (Library: OpenSSL 3.0.13 30 Jan 2024) | none | x25519 (32) | 315 | x25519 | no | TLS 1.3 | Server Temp Key: X25519, 253 bits |

## windows-2022

| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |
|---|---|---|---|---|---|---|---|---|
| (runner) |  | - | - | - | - | - | - | Windows 2022Server AMD64 |
| dotnet 8 | dotnet 8.0.34 | Microsoft Windows 10.0.20348 | X64 | none | secp384r1 (97) | 309+277 | secp256r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet latest installed | dotnet 11.0.1 | Microsoft Windows 10.0.20348 | X64 | none | secp384r1 (97) | 309+277 | secp256r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| python | python 3.14.11 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1520 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| node | node v24.24.0 | OpenSSL 3.5.10 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1590 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| go | go go1.27.5 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1576 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_128_GCM_SHA256 |
| java | java 25.0.5.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1585 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| os |  | - | - | - | - | - | - | Microsoft Windows Server 2022 Datacenter build 20348 |
| curl.exe (Schannel) | curl 8.21.0 (Windows) libcurl/8.21.0 Schannel zlib/1.3.2 WinIDN WinLDA | none | secp384r1 (97) | 333+301 | secp256r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| Windows PowerShell 5.1 (.NET Framework) | 533509 | none | secp384r1 (97) | 309+277 | secp256r1 | yes | TLS 1.3 | result: http 200 |
| PowerShell 7 |  | none | secp384r1 (97) | 309+277 | secp256r1 | yes | TLS 1.3 | result: http 200 |
| schannel curves before |  | - | - | - | - | - | - | NistP384, NistP256 |
| schannel curve policy on this runner |  | - | - | - | - | - | - | result: policy EccCurves = NistP384, NistP256 |
| schannel set curve order |  | - | - | - | - | - | - | result: X25519MLKEM768, curve25519, NistP256, NistP384 |
| after enabling: curl.exe (Schannel) |  | none | secp384r1 (97) | 333+301 | secp256r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| after enabling: Windows PowerShell 5.1 |  | none | secp384r1 (97) | 309+277 | secp256r1 | yes | TLS 1.3 | result: http 200 |
| after enabling: dotnet latest installed | dotnet 11.0.1 | Microsoft Windows 10.0.20348 | X64 | none | secp384r1 (97) | 309+277 | secp256r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |

## windows-2025

| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |
|---|---|---|---|---|---|---|---|---|
| (runner) |  | - | - | - | - | - | - | Windows 2025Server AMD64 |
| dotnet 8 | dotnet 8.0.34 | Microsoft Windows 10.0.26100 | X64 | none | secp384r1 (97), secp256r1 (65) | 378 | secp256r1 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet latest installed | dotnet 11.0.1 | Microsoft Windows 10.0.26100 | X64 | none | secp384r1 (97), secp256r1 (65) | 378 | secp256r1 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| python | python 3.14.11 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1520 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| node | node v24.24.0 | OpenSSL 3.5.10 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1590 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| go | go go1.27.5 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1576 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_128_GCM_SHA256 |
| java | java 25.0.5.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1585 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| os |  | - | - | - | - | - | - | Microsoft Windows Server 2025 Datacenter build 26100 |
| curl.exe (Schannel) | curl 8.21.0 (Windows) libcurl/8.21.0 Schannel zlib/1.3.2 WinIDN WinLDA | none | secp384r1 (97), secp256r1 (65) | 402 | secp256r1 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| Windows PowerShell 5.1 (.NET Framework) | 533509 | none | secp384r1 (97), secp256r1 (65) | 378 | secp256r1 | no | TLS 1.3 | result: http 200 |
| PowerShell 7 |  | none | secp384r1 (97), secp256r1 (65) | 378 | secp256r1 | no | TLS 1.3 | result: http 200 |
| schannel curves before |  | - | - | - | - | - | - | NistP384, NistP256 |
| schannel curve policy on this runner |  | - | - | - | - | - | - | result: policy EccCurves = NistP384, NistP256 |
| schannel set curve order |  | - | - | - | - | - | - | result: X25519MLKEM768, curve25519, NistP256, NistP384 |
| after enabling: curl.exe (Schannel) |  | none | x25519 (32), secp256r1 (65), secp384r1 (97) | 460 | x25519 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| after enabling: Windows PowerShell 5.1 |  | none | x25519 (32), secp256r1 (65), secp384r1 (97) | 436 | x25519 | no | TLS 1.3 | result: http 200 |
| after enabling: dotnet latest installed | dotnet 11.0.1 | Microsoft Windows 10.0.26100 | X64 | none | x25519 (32), secp256r1 (65), secp384r1 (97) | 436 | x25519 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |

