#!/usr/bin/env python3
"""A pass-through TCP relay that reads the unencrypted start of each TLS handshake.

It never terminates TLS and holds no keys: bytes are forwarded unchanged in both directions. The ClientHello,
the ServerHello (and, for TLS 1.2, the ServerKeyExchange) travel in clear text, so the relay can report which
key exchange groups a client offered, which key shares it sent, and which group the server selected.

Usage: observer.py <real server IP> <state directory> [listen port] [upstream port] [IPv4 listen address]
Writes one JSON object per connection to <state directory>/observed.jsonl. The label for a connection is read
from <state directory>/label.txt at accept time. Server names are not written: only whether SNI matched.
"""
import json, os, socket, struct, sys, threading, time

GROUPS = {
    0x0017: "secp256r1", 0x0018: "secp384r1", 0x0019: "secp521r1", 0x001D: "x25519", 0x001E: "x448",
    0x0100: "ffdhe2048", 0x0101: "ffdhe3072", 0x0102: "ffdhe4096", 0x0103: "ffdhe6144", 0x0104: "ffdhe8192",
    0x0200: "MLKEM512", 0x0201: "MLKEM768", 0x0202: "MLKEM1024",
    0x11EB: "SecP256r1MLKEM768", 0x11EC: "X25519MLKEM768", 0x11ED: "SecP384r1MLKEM1024",
    0x6399: "X25519Kyber768Draft00", 0x639A: "SecP256r1Kyber768Draft00",
}
VERSIONS = {0x0301: "TLS 1.0", 0x0302: "TLS 1.1", 0x0303: "TLS 1.2", 0x0304: "TLS 1.3"}
HRR_RANDOM = bytes.fromhex("cf21ad74e59a6111be1d8c021e65b891c2a211167abb8c5e079e09e2c8a8339c")
PQ_SIGNATURES = {0x0904: "mldsa44", 0x0905: "mldsa65", 0x0906: "mldsa87"}


def is_grease(value):
    return (value & 0x0F0F) == 0x0A0A and (value >> 8) == (value & 0xFF)


def group_name(value):
    return "GREASE" if is_grease(value) else GROUPS.get(value, f"0x{value:04x}")


class Reader:
    def __init__(self, data):
        self.data, self.pos = data, 0

    def take(self, n):
        chunk = self.data[self.pos:self.pos + n]
        if len(chunk) < n:
            raise ValueError("truncated")
        self.pos += n
        return chunk

    def u8(self): return self.take(1)[0]
    def u16(self): return struct.unpack(">H", self.take(2))[0]
    def u24(self): return int.from_bytes(self.take(3), "big")
    def vec(self, length_bytes): return self.take(int.from_bytes(self.take(length_bytes), "big"))
    def left(self): return len(self.data) - self.pos


def extensions(reader):
    found = {}
    if reader.left() < 2:
        return found
    block = Reader(reader.vec(2))
    while block.left() >= 4:
        kind = block.u16()
        found[kind] = block.vec(2)
    return found


def parse_client_hello(body, expected_name):
    r = Reader(body)
    r.u16(); r.take(32); r.vec(1)
    suites = r.vec(2)
    r.vec(1)
    ext = extensions(r)
    info = {"bytes": len(body) + 4, "cipher_suites": len(suites) // 2}
    if 0 in ext:
        names = Reader(Reader(ext[0]).vec(2))
        names.u8()
        info["sni_matches"] = names.vec(2).decode("ascii", "replace").lower() == expected_name
    if 43 in ext:
        v = Reader(Reader(ext[43]).vec(1))
        info["versions"] = [VERSIONS.get(x, "GREASE" if is_grease(x) else hex(x)) for x in (v.u16() for _ in range(v.left() // 2))]
        info["versions"] = [x for x in info["versions"] if x != "GREASE"]
    if 10 in ext:
        g = Reader(Reader(ext[10]).vec(2))
        info["groups"] = [n for n in (group_name(g.u16()) for _ in range(g.left() // 2)) if n != "GREASE"]
    shares = []
    if 51 in ext:
        k = Reader(Reader(ext[51]).vec(2))
        while k.left() >= 4:
            group = k.u16(); key = k.vec(2)
            if not is_grease(group):
                shares.append({"group": group_name(group), "bytes": len(key)})
    info["key_shares"] = shares
    if 13 in ext:
        s = Reader(Reader(ext[13]).vec(2))
        algs = [s.u16() for _ in range(s.left() // 2)]
        info["signature_algorithms"] = len(algs)
        info["pq_signature_algorithms"] = [PQ_SIGNATURES[a] for a in algs if a in PQ_SIGNATURES]
    if 16 in ext:
        a = Reader(Reader(ext[16]).vec(2)); protocols = []
        while a.left() > 0:
            protocols.append(a.vec(1).decode("ascii", "replace"))
        info["alpn"] = protocols
    return info


def parse_server_hello(body):
    r = Reader(body)
    legacy = r.u16(); random = r.take(32); r.vec(1)
    suite = r.u16(); r.u8()
    ext = extensions(r)
    info = {"retry_request": random == HRR_RANDOM, "cipher_suite": f"0x{suite:04x}", "version": VERSIONS.get(legacy, hex(legacy))}
    if 43 in ext:
        info["version"] = VERSIONS.get(struct.unpack(">H", ext[43][:2])[0], "?")
    if 51 in ext and len(ext[51]) >= 2:
        info["group"] = group_name(struct.unpack(">H", ext[51][:2])[0])
        if len(ext[51]) >= 4:
            info["key_share_bytes"] = struct.unpack(">H", ext[51][2:4])[0]
    return info


class Handshakes:
    """Reassembles handshake messages from the plaintext TLS records of one direction."""
    def __init__(self):
        self.raw, self.stream, self.stopped = b"", b"", False

    def feed(self, data):
        messages = []
        if self.stopped:
            return messages
        self.raw += data
        while len(self.raw) >= 5:
            kind, length = self.raw[0], struct.unpack(">H", self.raw[3:5])[0]
            if kind not in (20, 21, 22, 23) or length > 18432:
                self.stopped = True
                break
            if len(self.raw) < 5 + length:
                break
            payload, self.raw = self.raw[5:5 + length], self.raw[5 + length:]
            if kind == 22:
                self.stream += payload
            elif kind == 23:
                messages.append(("application_data", b""))
                self.stopped = True
                break
            elif kind == 20:
                messages.append(("change_cipher_spec", b""))
        while len(self.stream) >= 4:
            length = int.from_bytes(self.stream[1:4], "big")
            if len(self.stream) < 4 + length:
                break
            messages.append((self.stream[0], self.stream[4:4 + length]))
            self.stream = self.stream[4 + length:]
        return messages


def relay(client, server_ip, upstream_port, state, expected_name, lock):
    started = time.perf_counter()
    try:
        label = open(os.path.join(state, "label.txt")).read().strip()
    except OSError:
        label = "(none)"
    record = {"label": label, "client_hellos": [], "server": [], "events": []}
    try:
        upstream = socket.create_connection((server_ip, upstream_port), timeout=20)
    except OSError as error:
        record["error"] = f"upstream: {type(error).__name__}"
        client.close()
        with lock:
            open(os.path.join(state, "observed.jsonl"), "a").write(json.dumps(record) + "\n")
        return
    c2s, s2c = Handshakes(), Handshakes()
    done = threading.Event()

    def pump(source, sink, parser, from_client):
        try:
            while True:
                data = source.recv(65536)
                if not data:
                    break
                now = round((time.perf_counter() - started) * 1000, 1)
                try:
                    for kind, body in parser.feed(data):
                        if from_client and kind == 1:
                            hello = parse_client_hello(body, expected_name); hello["at_ms"] = now
                            record["client_hellos"].append(hello)
                        elif not from_client and kind == 2:
                            hello = parse_server_hello(body); hello["at_ms"] = now
                            record["server"].append(hello)
                        elif not from_client and kind == 12 and len(body) >= 4 and body[0] == 3:
                            record["tls12_curve"] = group_name(struct.unpack(">H", body[1:3])[0])
                        elif from_client and kind in ("change_cipher_spec", "application_data", 16) and "client_second_flight_ms" not in record and record["server"]:
                            record["client_second_flight_ms"] = now
                except (ValueError, IndexError, struct.error) as error:
                    record["events"].append(f"parse: {type(error).__name__}")
                    parser.stopped = True
                sink.sendall(data)
        except OSError:
            pass
        finally:
            done.set()
            for s in (source, sink):
                try: s.shutdown(socket.SHUT_RDWR)
                except OSError: pass

    threads = [threading.Thread(target=pump, args=(client, upstream, c2s, True), daemon=True),
               threading.Thread(target=pump, args=(upstream, client, s2c, False), daemon=True)]
    for t in threads: t.start()
    for t in threads: t.join(timeout=60)
    client.close(); upstream.close()
    with lock:
        with open(os.path.join(state, "observed.jsonl"), "a") as out:
            out.write(json.dumps(record) + "\n")


def main():
    server_ip, state = sys.argv[1], sys.argv[2]
    port = int(sys.argv[3]) if len(sys.argv) > 3 else 443
    upstream_port = int(sys.argv[4]) if len(sys.argv) > 4 else 443
    expected_name = open(os.path.join(state, "host.txt")).read().strip().lower()
    lock = threading.Lock()
    listeners = []
    address4 = sys.argv[5] if len(sys.argv) > 5 else "127.0.0.1"
    for family, address in ((socket.AF_INET, address4), (socket.AF_INET6, "::1")):
        try:
            listener = socket.socket(family, socket.SOCK_STREAM)
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind((address, port)); listener.listen(64)
            listeners.append(listener)
        except OSError as error:
            print(f"cannot listen on {address}:{port}: {error}", flush=True)
    if not listeners:
        sys.exit(1)
    open(os.path.join(state, "observer.ready"), "w").write(str(len(listeners)))

    def accept(listener):
        while True:
            try:
                connection, _ = listener.accept()
            except OSError:
                return
            threading.Thread(target=relay, args=(connection, server_ip, upstream_port, state, expected_name, lock), daemon=True).start()

    for listener in listeners[1:]:
        threading.Thread(target=accept, args=(listener,), daemon=True).start()
    accept(listeners[0])


if __name__ == "__main__":
    main()
