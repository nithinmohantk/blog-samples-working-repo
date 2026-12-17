const tls = require('tls');
const host = process.argv[2];
console.log('node', process.version, '| OpenSSL', process.versions.openssl);
const socket = tls.connect({ host, port: 443, servername: host }, () => {
  console.log('result:', socket.getProtocol(), socket.getCipher().name, 'ephemeral:', JSON.stringify(socket.getEphemeralKeyInfo()));
  socket.end();
});
socket.setTimeout(20000, () => { console.log('result: timeout'); socket.destroy(); });
socket.on('error', e => { console.log('result: error', e.code || e.message); process.exitCode = 1; });
