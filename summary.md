## macos-15

| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |
|---|---|---|---|---|---|---|---|---|
| (runner) |  | - | - | - | - | - | - | Darwin 24.6.0 arm64 |
| dotnet 8 | dotnet 8.0.34 | Darwin 24.6.0 Darwin Kernel Version 24.6.0: Sun Oct 11 | none | none | 191 | secp521r1 | no | TLS 1.2 | result: HttpClient HTTP/1.1 status 200 |
| dotnet latest installed | dotnet 11.0.1 | macOS 15.8.3 | Arm64 | none | none | 191 | secp521r1 | no | TLS 1.2 | result: HttpClient HTTP/1.1 status 200 |
| python | python 3.14.10 | OpenSSL 3.5.9 29 Sep 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1538 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| node | node v24.23.0 | OpenSSL 3.5.9 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1608 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| go | go go1.27.5 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1594 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_256_GCM_SHA384 |
| java | java 25.0.5.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1615 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| system curl | curl 8.7.1 (x86_64-apple-darwin24.0) libcurl/8.7.1 (SecureTransport) L | none | x25519 (32) | 341+442 | secp521r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| swift URLSession | swift URLSession | macOS Version 15.8.3 (Build 24H241) | none | x25519 (32) | 512+432 | secp521r1 | yes | TLS 1.3 | result: http 200 |

## macos-26

| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |
|---|---|---|---|---|---|---|---|---|
| (runner) |  | - | - | - | - | - | - | Darwin 25.6.0 arm64 |
| dotnet 8 | dotnet 8.0.34 | Darwin 25.6.0 Darwin Kernel Version 25.6.0: Mon Oct 12 | none | none | 191 | secp521r1 | no | TLS 1.2 | result: HttpClient HTTP/1.1 status 200 |
| dotnet latest installed | dotnet 11.0.1 | macOS 26.7.3 | Arm64 | none | none | 191 | secp521r1 | no | TLS 1.2 | result: HttpClient HTTP/1.1 status 200 |
| python | python 3.14.10 | OpenSSL 3.5.9 29 Sep 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1538 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| node | node v24.23.0 | OpenSSL 3.5.9 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1608 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| go | go go1.27.5 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1594 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_256_GCM_SHA384 |
| java | java 25.0.5.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1615 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| system curl | curl 8.7.1 (x86_64-apple-darwin25.0) libcurl/8.7.1 (SecureTransport) L | none | x25519 (32) | 341+442 | secp521r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| swift URLSession | swift URLSession | macOS Version 26.7.3 (Build 25G342) | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1554 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 |

## ubuntu-24.04

| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |
|---|---|---|---|---|---|---|---|---|
| (runner) |  | - | - | - | - | - | - | Linux 7.0.0-1020-azure x86_64 |
| dotnet-runtime:8.0 | dotnet 8.0.34 | Debian GNU/Linux 12 (bookworm) | X64 | none | x25519 (32) | 308+409 | secp521r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:8.0-alpine | dotnet 8.0.34 | Alpine Linux v3.24 | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1535 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:8.0-noble | dotnet 8.0.34 | Ubuntu 24.04.5 LTS | X64 | none | x25519 (32) | 304+405 | secp521r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:8.0-azurelinux3.0 | dotnet 8.0.34 | Microsoft Azure Linux 3.0 | X64 | none | x25519 (32) | 304+405 | secp521r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:9.0 | dotnet 9.0.23 | Debian GNU/Linux 12 (bookworm) | X64 | none | x25519 (32) | 308+409 | secp521r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:9.0-alpine | dotnet 9.0.23 | Alpine Linux v3.24 | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1535 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:9.0-noble | dotnet 9.0.23 | Ubuntu 24.04.5 LTS | X64 | none | x25519 (32) | 304+405 | secp521r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:10.0 | dotnet 10.0.16 | Ubuntu 24.04.5 LTS | X64 | none | x25519 (32) | 304+405 | secp521r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:10.0-alpine | dotnet 10.0.16 | Alpine Linux v3.24 | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1535 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:10.0-azurelinux3.0 | dotnet 10.0.16 | Microsoft Azure Linux 3.0 | X64 | none | x25519 (32) | 304+405 | secp521r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:10.0-noble-chiseled | dotnet 10.0.16 | Ubuntu 24.04.5 LTS | X64 | none | x25519 (32) | 304+405 | secp521r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:11.0 | dotnet 11.0.1 | Ubuntu 26.04.1 LTS | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1544 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:11.0-alpine | dotnet 11.0.1 | Alpine Linux v3.24 | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1535 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:11.0-azurelinux3.0 | dotnet 11.0.1 | Microsoft Azure Linux 3.0 | X64 | none | x25519 (32) | 304+405 | secp521r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet-runtime:11.0-resolute-chiseled | dotnet 11.0.1 | Ubuntu 26.04.1 LTS | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1544 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| python:3.9 | python 3.9.25 | OpenSSL 3.5.1 1 Jul 2025 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1573 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.11 | python 3.11.18 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1547 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.12 | python 3.12.16 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1547 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.13 | python 3.13.18 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1547 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.14 | python 3.14.11 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1547 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.12-alpine | python 3.12.16 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1538 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.14-alpine | python 3.14.11 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1538 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.12-bookworm | python 3.12.16 | OpenSSL 3.0.22 25 Aug 2026 | none | x25519 (32) | 512+512 | secp521r1 | yes | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| python:3.14-bookworm | python 3.14.11 | OpenSSL 3.0.22 25 Aug 2026 | none | x25519 (32) | 512+512 | secp521r1 | yes | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| node:18 | node v18.20.8 | OpenSSL 3.0.16 | none | x25519 (32) | 389+490 | secp521r1 | yes | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"ECDH","name":"secp521r1","size" |
| node:20 | node v20.20.2 | OpenSSL 3.0.19 | none | x25519 (32) | 389+490 | secp521r1 | yes | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"ECDH","name":"secp521r1","size" |
| node:22 | node v22.24.0 | OpenSSL 3.5.10 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1608 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {} |
| node:24 | node v24.24.0 | OpenSSL 3.5.10 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1608 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| node:25 | node v25.9.0 | OpenSSL 3.5.5 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1608 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {} |
| node:26 | node v26.15.1 | OpenSSL 3.5.10 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1608 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| java:8 | java 1.8.0_514 | Temurin | none | secp256r1 (65) | 398 | secp256r1 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:11 | java 11.0.33.1 | Eclipse Adoptium | none | x25519 (32) | 381+482 | secp521r1 | yes | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:17 | java 17.0.21.1 | Eclipse Adoptium | none | x25519 (32), secp256r1 (65) | 462 | secp256r1 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:21 | java 21.0.13.1 | Eclipse Adoptium | none | x25519 (32), secp256r1 (65) | 462 | secp256r1 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:25 | java 25.0.5.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1615 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:26 | java 26.0.2.1 | Eclipse Adoptium | none | x25519 (32), secp256r1 (65) | 462 | secp256r1 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| java:27 | java 27.0.1.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1618 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| go:1.22 | go go1.22.12 | none | x25519 (32) | 273+374 | secp521r1 | yes | TLS 1.3 | result: TLS 1.3 TLS_AES_256_GCM_SHA384 |
| go:1.23 | go go1.23.12 | X25519Kyber768Draft00 | X25519Kyber768Draft00 (1216), x25519 (32) | 1493+374 | secp521r1 | yes | TLS 1.3 | result: TLS 1.3 TLS_AES_256_GCM_SHA384 |
| go:1.24 | go go1.24.13 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1493 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_256_GCM_SHA384 |
| go:1.25 | go go1.25.14 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1519 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_256_GCM_SHA384 |
| go:1.26 | go go1.26.12 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1588 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_256_GCM_SHA384 |
| go:1.27 | go go1.27.5 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1594 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_256_GCM_SHA384 |
| ubuntu:22.04 curl | curl 7.81.0 (x86_64-pc-linux-gnu) libcurl/7.81.0 OpenSSL/3.0.2 zlib/1. | none | x25519 (32) | 512+512 | secp521r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| ubuntu:22.04 openssl | OpenSSL 3.0.2 15 Mar 2022 (Library: OpenSSL 3.0.2 15 Mar 2022) | none | x25519 (32) | 333+434 | secp521r1 | yes | TLS 1.3 | Server Temp Key: ECDH, secp521r1, 521 bits |
| ubuntu:24.04 curl | curl 8.5.0 (x86_64-pc-linux-gnu) libcurl/8.5.0 OpenSSL/3.0.13 zlib/1.3 | none | x25519 (32) | 512+512 | secp521r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| ubuntu:24.04 openssl | OpenSSL 3.0.13 30 Jan 2024 (Library: OpenSSL 3.0.13 30 Jan 2024) | none | x25519 (32) | 333+434 | secp521r1 | yes | TLS 1.3 | Server Temp Key: ECDH, secp521r1, 521 bits |
| ubuntu:26.04 curl | curl 8.18.0 (x86_64-pc-linux-gnu) libcurl/8.18.0 OpenSSL/3.5.5 zlib/1. | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1591 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| ubuntu:26.04 openssl | OpenSSL 3.5.5 27 Jan 2026 (Library: OpenSSL 3.5.5 27 Jan 2026) | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1573 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| debian:12 curl | curl 7.88.1 (x86_64-pc-linux-gnu) libcurl/7.88.1 OpenSSL/3.0.22 zlib/1 | none | x25519 (32) | 512+512 | secp521r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| debian:12 openssl | OpenSSL 3.0.22 25 Aug 2026 (Library: OpenSSL 3.0.22 25 Aug 2026) | none | x25519 (32) | 337+438 | secp521r1 | yes | TLS 1.3 | Server Temp Key: ECDH, secp521r1, 521 bits |
| debian:13 curl | curl 8.14.1 (x86_64-pc-linux-gnu) libcurl/8.14.1 OpenSSL/3.5.10 zlib/1 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1591 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| debian:13 openssl | OpenSSL 3.5.10 1 Dec 2026 (Library: OpenSSL 3.5.10 1 Dec 2026) | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1573 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| alpine:3.20 curl | curl 8.14.1 (x86_64-alpine-linux-musl) libcurl/8.14.1 OpenSSL/3.3.7 zl | none | x25519 (32) | 512+512 | secp521r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| alpine:3.20 openssl | OpenSSL 3.3.7 7 Apr 2026 (Library: OpenSSL 3.3.7 7 Apr 2026) | none | x25519 (32) | 339+440 | secp521r1 | yes | TLS 1.3 | Server Temp Key: ECDH, secp521r1, 521 bits |
| alpine:3.22 curl | curl 8.14.1 (x86_64-alpine-linux-musl) libcurl/8.14.1 OpenSSL/3.5.10 z | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1582 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| alpine:3.22 openssl | OpenSSL 3.5.10 1 Dec 2026 (Library: OpenSSL 3.5.10 1 Dec 2026) | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1564 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| alpine:3.23 curl | curl 8.23.0 (x86_64-alpine-linux-musl) libcurl/8.23.0 OpenSSL/3.5.10 z | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1582 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| alpine:3.23 openssl | OpenSSL 3.5.10 1 Dec 2026 (Library: OpenSSL 3.5.10 1 Dec 2026) | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1564 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| amazonlinux:2023 curl | curl 8.21.0 (x86_64-amazon-linux-gnu) libcurl/8.21.0 OpenSSL/3.5.8 zli | none | x25519 (32) | 512+512 | secp521r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| ubi9 curl | curl 7.76.1 (x86_64-koji-linux-gnu) libcurl/7.76.1 OpenSSL/3.5.10 zlib | none | x25519 (32) | 512+512 | secp521r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| ubi10 curl | curl 8.12.1 (x86_64-koji-linux-gnu) libcurl/8.12.1 OpenSSL/3.5.10 zlib | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), x25519 (32) | 1579 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| azurelinux:3.0 curl | curl 8.11.1 (x86_64-pc-linux-gnu) libcurl/8.11.1 OpenSSL/3.3.7 zlib/1. | none | x25519 (32) | 512+512 | secp521r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| curlimages/curl:latest | curl 8.24.0 (x86_64-pc-linux-musl) libcurl/8.24.0 OpenSSL/3.5.10 zlib/ | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1582 | X25519MLKEM768 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| powershell:latest (container) | 7.4.2 | none | x25519 (32) | 342+443 | secp521r1 | yes | TLS 1.3 | result: http 200 |
| x00 tool version |  | - | - | - | - | - | - | OpenSSL 3.5.10 1 Dec 2026 (Library: OpenSSL 3.5.10 1 Dec 2026) |
| x01 default groups | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1573 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x02 hybrid only: X25519MLKEM768 | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1515 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x03 classical only: X25519 |  | none | x25519 (32) | 339 | - | no | - | 8057FCB8C67F0000:error:0A00042E:SSL routines:ssl3_read_bytes:tlsv1 alert protocol version: |
| x04 classical share first, hybrid also supported | Protocol version: TLSv1.3 | X25519MLKEM768 | x25519 (32) | 341+1525 | X25519MLKEM768 | yes | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x05 hybrid share first, classical also supported | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1525 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x06 both key shares sent | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1561 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x07 secp256r1 only | Protocol version: TLSv1.3 | none | secp256r1 (65) | 372 | secp256r1 | no | TLS 1.3 | Peer Temp Key: ECDH, prime256v1, 256 bits |
| x08 secp384r1 only | Protocol version: TLSv1.3 | none | secp384r1 (97) | 404 | secp384r1 | no | TLS 1.3 | Peer Temp Key: ECDH, secp384r1, 384 bits |
| x09 secp521r1 only | Protocol version: TLSv1.3 | none | secp521r1 (133) | 440 | secp521r1 | no | TLS 1.3 | Peer Temp Key: ECDH, secp521r1, 521 bits |
| x10 x448 only |  | none | x448 (56) | 363 | - | no | - | 8067F5350A7F0000:error:0A00042E:SSL routines:ssl3_read_bytes:tlsv1 alert protocol version: |
| x11 ffdhe2048 only |  | none | ffdhe2048 (256) | 555 | - | no | - | 80E723F7B77F0000:error:0A00042E:SSL routines:ssl3_read_bytes:tlsv1 alert protocol version: |
| x12 SecP256r1MLKEM768 only |  | SecP256r1MLKEM768 | SecP256r1MLKEM768 (1249) | 1548 | - | no | - | 8037AF88717F0000:error:0A00042E:SSL routines:ssl3_read_bytes:tlsv1 alert protocol version: |
| x13 SecP384r1MLKEM1024 only |  | SecP384r1MLKEM1024 | SecP384r1MLKEM1024 (1665) | 1964 | - | no | - | 80377937467F0000:error:0A00042E:SSL routines:ssl3_read_bytes:tlsv1 alert protocol version: |
| x14 pure MLKEM768 only |  | MLKEM768 | MLKEM768 (1184) | 1483 | - | no | - | 805720AFAE7F0000:error:0A00042E:SSL routines:ssl3_read_bytes:tlsv1 alert protocol version: |
| x15 secp256r1 share first, hybrid also supported | Protocol version: TLSv1.3 | X25519MLKEM768 | secp256r1 (65) | 374+1525 | X25519MLKEM768 | yes | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x16 TLS 1.2 only | Protocol version: TLSv1.2 | none | none | 231 | secp521r1 | no | TLS 1.2 | Peer Temp Key: ECDH, secp521r1, 521 bits |
| x18 TLS 1.3, AES-128-GCM suite, hybrid | Protocol version: TLSv1.3 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1511 | X25519MLKEM768 | no | TLS 1.3 | Negotiated TLS1.3 group: X25519MLKEM768 |
| x19 TLS 1.3, ChaCha20 suite, hybrid |  | X25519MLKEM768 | X25519MLKEM768 (1216) | 1511 | - | no | - | 8017B036667F0000:error:0A00042E:SSL routines:ssl3_read_bytes:tlsv1 alert protocol version: |
| t1 timing, hybrid X25519MLKEM768 | | n=40 | hello bytes 1515 | first server reply median 134.8 ms | X25519MLKEM768 | 0 | final ServerHello median 134.8 ms | client second flight median 136.3 ms |
| t2 timing, classical X25519 | | n=40 | hello bytes 339 | first server reply median - ms |  | 0 | final ServerHello median - ms | client second flight median - ms |
| t3 timing, classical share first | | n=40 | hello bytes 341 | first server reply median 133.1 ms | X25519MLKEM768 | 40 | final ServerHello median 268.6 ms | client second flight median 133.6 ms |
| d1 app view, hybrid handshake |  | X25519MLKEM768 | X25519MLKEM768 (1216) | 1533 | X25519MLKEM768 | no | TLS 1.3 | {"headerNames":["Accept","CLIENT-IP","DISGUISED-HOST","Host","Max-Forwards","User-Agent"," |
| d2 app view, classical handshake |  | none | x25519 (32) | 512 | - | no | - | result: no /tls endpoint on this target |
| d3 app view, TLS 1.2 |  | none | none | 245 | secp521r1 | no | TLS 1.2 | {"headerNames":["Accept","CLIENT-IP","DISGUISED-HOST","Host","Max-Forwards","User-Agent"," |
| c01 dotnet 11, default OpenSSL configuration | dotnet 11.0.1 | Ubuntu 26.04.1 LTS | X64 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1544 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| c02 dotnet 11, OPENSSL_CONF requires the hybrid group | dotnet 11.0.1 | Ubuntu 26.04.1 LTS | X64 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1486 | X25519MLKEM768 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| c03 dotnet 11, OPENSSL_CONF classical groups only | dotnet 11.0.1 | Ubuntu 26.04.1 LTS | X64 | none | x25519 (32) | 314+379 | secp384r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| c04 dotnet 8 (noble, OpenSSL 3.0), OPENSSL_CONF requires the hybrid group | dotnet 8.0.34 | Ubuntu 24.04.5 LTS | X64 | none | x25519 (32) | 304+405 | secp521r1 | yes | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| c05 python 3.14, OPENSSL_CONF requires the hybrid group | python 3.14.11 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216) | 1489 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| runner curl | curl 8.5.0 (x86_64-pc-linux-gnu) libcurl/8.5.0 OpenSSL/3.0.13 zlib/1.3 | none | x25519 (32) | 512+512 | secp521r1 | yes | TLS 1.3 | result: http 200 over HTTP/1.1 |
| runner openssl | OpenSSL 3.0.13 30 Jan 2024 (Library: OpenSSL 3.0.13 30 Jan 2024) | none | x25519 (32) | 333+434 | secp521r1 | yes | TLS 1.3 | Server Temp Key: ECDH, secp521r1, 521 bits |

## windows-2022

| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |
|---|---|---|---|---|---|---|---|---|
| (runner) |  | - | - | - | - | - | - | Windows 2022Server AMD64 |
| dotnet 8 | dotnet 8.0.34 | Microsoft Windows 10.0.20348 | X64 | none | secp384r1 (97) | 327 | secp384r1 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet latest installed | dotnet 11.0.1 | Microsoft Windows 10.0.20348 | X64 | none | secp384r1 (97) | 327 | secp384r1 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| python | python 3.14.11 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1538 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| node | node v24.24.0 | OpenSSL 3.5.10 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1608 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| go | go go1.27.5 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1594 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_256_GCM_SHA384 |
| java | java 25.0.5.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1603 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| os |  | - | - | - | - | - | - | Microsoft Windows Server 2022 Datacenter build 20348 |
| curl.exe (Schannel) | curl 8.21.0 (Windows) libcurl/8.21.0 Schannel zlib/1.3.2 WinIDN WinLDA | none | secp384r1 (97) | 351 | secp384r1 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| Windows PowerShell 5.1 (.NET Framework) | 533509 | none | secp384r1 (97) | 327 | secp384r1 | no | TLS 1.3 | result: http 200 |
| PowerShell 7 |  | none | secp384r1 (97) | 327 | secp384r1 | no | TLS 1.3 | result: http 200 |
| schannel curves before |  | - | - | - | - | - | - | NistP384, NistP256 |
| schannel curve policy on this runner |  | - | - | - | - | - | - | result: policy EccCurves = NistP384, NistP256 |
| schannel set curve order |  | - | - | - | - | - | - | result: X25519MLKEM768, curve25519, NistP256, NistP384 |
| after enabling: curl.exe (Schannel) |  | none | secp384r1 (97) | 351 | secp384r1 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| after enabling: Windows PowerShell 5.1 |  | none | secp384r1 (97) | 327 | secp384r1 | no | TLS 1.3 | result: http 200 |
| after enabling: dotnet latest installed | dotnet 11.0.1 | Microsoft Windows 10.0.20348 | X64 | none | secp384r1 (97) | 327 | secp384r1 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |

## windows-2025

| Client | Client version | Offers PQ groups | Key shares sent | ClientHello bytes | Server chose | Retry | Version | Client says |
|---|---|---|---|---|---|---|---|---|
| (runner) |  | - | - | - | - | - | - | Windows 2025Server AMD64 |
| dotnet 8 | dotnet 8.0.34 | Microsoft Windows 10.0.26100 | X64 | none | secp384r1 (97), secp256r1 (65) | 396 | secp384r1 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| dotnet latest installed | dotnet 11.0.1 | Microsoft Windows 10.0.26100 | X64 | none | secp384r1 (97), secp256r1 (65) | 396 | secp384r1 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |
| python | python 3.14.11 | OpenSSL 3.5.10 1 Dec 2026 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1538 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 group: (not exposed by this Python) |
| node | node v24.24.0 | OpenSSL 3.5.10 | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1608 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 ephemeral: {"type":"TLSGroup","name":"X25519MLKEM76 |
| go | go go1.27.5 | X25519MLKEM768, SecP256r1MLKEM768, SecP384r1MLKEM1024 | X25519MLKEM768 (1216), secp384r1 (97) | 1594 | X25519MLKEM768 | no | TLS 1.3 | result: TLS 1.3 TLS_AES_256_GCM_SHA384 |
| java | java 25.0.5.1 | Eclipse Adoptium | X25519MLKEM768 | X25519MLKEM768 (1216), x25519 (32) | 1603 | X25519MLKEM768 | no | TLS 1.3 | result: TLSv1.3 TLS_AES_256_GCM_SHA384 |
| os |  | - | - | - | - | - | - | Microsoft Windows Server 2025 Datacenter build 26100 |
| curl.exe (Schannel) | curl 8.21.0 (Windows) libcurl/8.21.0 Schannel zlib/1.3.2 WinIDN WinLDA | none | secp384r1 (97), secp256r1 (65) | 420 | secp384r1 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| Windows PowerShell 5.1 (.NET Framework) | 533509 | none | secp384r1 (97), secp256r1 (65) | 396 | secp384r1 | no | TLS 1.3 | result: http 200 |
| PowerShell 7 |  | none | secp384r1 (97), secp256r1 (65) | 396 | secp384r1 | no | TLS 1.3 | result: http 200 |
| schannel curves before |  | - | - | - | - | - | - | NistP384, NistP256 |
| schannel curve policy on this runner |  | - | - | - | - | - | - | result: policy EccCurves = NistP384, NistP256 |
| schannel set curve order |  | - | - | - | - | - | - | result: X25519MLKEM768, curve25519, NistP256, NistP384 |
| after enabling: curl.exe (Schannel) |  | none | x25519 (32), secp256r1 (65), secp384r1 (97) | 478 | secp384r1 | no | TLS 1.3 | result: http 200 over HTTP/1.1 |
| after enabling: Windows PowerShell 5.1 |  | none | x25519 (32), secp256r1 (65), secp384r1 (97) | 454 | secp384r1 | no | TLS 1.3 | result: http 200 |
| after enabling: dotnet latest installed | dotnet 11.0.1 | Microsoft Windows 10.0.26100 | X64 | none | x25519 (32), secp256r1 (65), secp384r1 (97) | 454 | secp384r1 | no | TLS 1.3 | result: HttpClient HTTP/1.1 status 200 |

