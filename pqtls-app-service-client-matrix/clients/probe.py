import socket, ssl, sys
host = sys.argv[1]
print("python", sys.version.split()[0], "|", ssl.OPENSSL_VERSION)
context = ssl.create_default_context()
with socket.create_connection((host, 443), timeout=20) as raw:
    with context.wrap_socket(raw, server_hostname=host) as tls:
        group = tls.group() if hasattr(tls, "group") else "(not exposed by this Python)"
        print("result:", tls.version(), tls.cipher()[0], "group:", group)
