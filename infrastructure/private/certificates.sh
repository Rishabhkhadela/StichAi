#!/usr/bin/env bash
# certificates.sh HOST [DAYS]   an authority of this host and certificates for PostgreSQL,
# Redis and the gateway. Existing files are never replaced. Move the folder away to renew.
# The testers' browsers have to trust certs/ca.crt, or gateway.crt and gateway.key are
# replaced with a certificate that they trust already.
set -euo pipefail
host="${1:?Name the private host, for example stitchai.internal}"
days="${2:-365}"
[[ "$host" =~ ^[A-Za-z0-9.-]+$ ]] || { echo "not a host name" >&2; exit 1; }
cd "$(dirname "$0")"
[ ! -e certs ] || { echo "certs exists already. Nothing was changed." >&2; exit 1; }
umask 077
mkdir certs.new
trap 'rm -rf certs.new' EXIT
cd certs.new
printf '[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN=StitchAI private authority\n[ca]\nbasicConstraints=critical,CA:TRUE,pathlen:0\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n' > ca.cnf
openssl req -x509 -newkey rsa:3072 -nodes -sha256 -days "$((days * 3))" -config ca.cnf -extensions ca -keyout ca.key -out ca.crt 2> /dev/null
for row in postgres:postgres redis:redis "gateway:$host"; do
  name="${row%%:*}"
  dns="${row#*:}"
  printf '[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN=%s\n[leaf]\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:%s\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n' "$dns" "$dns" > leaf.cnf
  openssl req -newkey rsa:3072 -nodes -sha256 -config leaf.cnf -keyout "$name.key" -out leaf.csr 2> /dev/null
  openssl x509 -req -in leaf.csr -CA ca.crt -CAkey ca.key -set_serial "0x$(openssl rand -hex 16)" -days "$days" -sha256 -extfile leaf.cnf -extensions leaf -out "$name.crt" 2> /dev/null
  openssl verify -CAfile ca.crt "$name.crt" > /dev/null
done
rm -f leaf.cnf leaf.csr ca.cnf
# The services read the public parts as users of their own. The keys stay with root.
chmod 644 ./*.crt
cd ..
mv certs.new certs
chmod 755 certs
trap - EXIT
echo "Made certs for $host, valid for $days days. Move certs/ca.key off this host."
