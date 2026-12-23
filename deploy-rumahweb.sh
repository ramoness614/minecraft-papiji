#!/usr/bin/env bash
# First installation only, for the existing Rumahweb Compose + Caddy VPS.
set -Eeuo pipefail
umask 077
domain=minecraft14.cloud
root=/opt/sea-monster-hunter
cfg=/opt/lkpd/Caddyfile
rev=5fa06be9837add1d99c1e0f22ceb3e06f8a5acac
die(){ echo "STOP: $*" >&2; exit 1; }
[[ $EUID == 0 ]] || die "Jalankan sebagai root"
for tool in docker curl ss flock cmp sha256sum; do command -v "$tool" >/dev/null || die "$tool tidak tersedia"; done
exec 9>/run/lock/sea-monster-install.lock
flock -n 9 || die "Instalasi lain sedang berlangsung"
docker compose version
[[ -f $cfg && ! -L $cfg ]] || die "Periksa $cfg"
[[ ! -e $root && ! -L $root ]] || die "$root sudah ada, tidak ditimpa"
[[ -z $(docker ps -aq --filter label=com.docker.compose.project=sea-monster-hunter) ]] || die "Proyek game sudah ada"
listeners=$(ss -Hltn '( sport = :8765 or sport = :8766 )')
[[ -z "$listeners" ]] || die "Port 8765 atau 8766 sudah dipakai"
ids=$(cd /opt/lkpd && docker compose ps -q)
[[ "$ids" =~ ^[a-f0-9]{12,64}$ ]] || die "Proyek lkpd harus memiliki satu container aktif"
[[ $(docker inspect -f '{{.HostConfig.NetworkMode}}' "$ids") == host ]] || die "Caddy tidak memakai jaringan host"
docker exec "$ids" caddy version
docker exec "$ids" cat /etc/caddy/Caddyfile | cmp -s - "$cfg" || die "Mount Caddyfile tidak cocok"
if grep -Fiq "$domain" "$cfg"; then die "Domain sudah diatur. Periksa sebelum mengubahnya"; fi
tmp=$(mktemp -d /opt/.hunter-XXXXXXXX)
backup=
changed=0
started=0
created=0
finish(){
 local result=$?
 trap - EXIT
 set +e
 if ((result)); then
  if ((changed)); then
   if cmp -s "$tmp/next" "$cfg"; then
    cat "$backup" > "$cfg" && docker exec "$ids" caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile || echo "Periksa pemulihan Caddy dari $backup"
   else echo "Konfigurasi berubah, periksa $backup"; fi
  fi
  if ((started)); then docker compose -p sea-monster-hunter -f "$root/compose.yaml" down; fi
  if ((created)); then mv "$root" "$tmp/failed-install"; fi
  echo "Instalasi terhenti. Direktori pemeriksaan $tmp"
 else rm -rf -- "$tmp"; fi
 exit "$result"
}
trap finish EXIT
trap 'exit 130' INT TERM
cp "$cfg" "$tmp/original"
cp "$cfg" "$tmp/next"
printf '\n%s {\n    reverse_proxy 127.0.0.1:8765\n}\n' "$domain" >> "$tmp/next"
docker exec -i "$ids" caddy validate --config - --adapter caddyfile < "$tmp/next"
mkdir "$tmp/game"
cd "$tmp/game"
for f in game.html server.py test_server.py; do
 curl -fsSL --proto '=https' --retry 2 --max-time 60 "https://raw.githubusercontent.com/ramoness614/minecraft-papiji/$rev/$f" -o "$f"
done
sha256sum -c <<'HASH'
de6040b595ed4e1f135ac00003f69b0c0b9e323d776ee770b533fea6f628033e  game.html
a37e5c439dd150db9d3d4f937f46cf7a2e86f73564e76de75b0929c40927360c  server.py
07dbf8060a57c0c281955801f246ac6b346e8a8a2045d749815770957e8d31f3  test_server.py
HASH
cat > Dockerfile <<'DOCKER'
FROM python:3.12-slim
WORKDIR /game
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HUNTER_DB=/data/players.sqlite
RUN mkdir /data && chown 10001:10001 /data
COPY --chown=10001:10001 server.py game.html test_server.py ./
USER 10001:10001
RUN python -m unittest
CMD ["python","server.py"]
DOCKER
cat > compose.yaml <<'YAML'
services:
  game:
    build: .
    restart: unless-stopped
    network_mode: host
    read_only: true
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    environment:
      HUNTER_BIND: 127.0.0.1
    volumes:
      - players:/data
volumes:
  players:
YAML
docker compose -p sea-monster-hunter -f compose.yaml build
cd /opt
mv -T "$tmp/game" "$root"
created=1
started=1
docker compose -p sea-monster-hunter -f "$root/compose.yaml" up -d
curl -fsS --retry 8 --retry-connrefused --retry-delay 1 --max-time 5 http://127.0.0.1:8765/ -o "$tmp/public"
grep -q 'Sea Monster Hunter' "$tmp/public"
if grep -q 'kodenya adalah' "$tmp/public"; then die "Halaman admin terdeteksi di port pemain"; fi
curl -fsS --max-time 5 http://127.0.0.1:8766/ -o "$tmp/local"
grep -q 'kodenya adalah' "$tmp/local"
rm -f "$tmp/local"
cmp -s "$tmp/original" "$cfg" || die "Caddyfile berubah saat instalasi"
backup=$(mktemp /opt/lkpd/Caddyfile.hunter-backup-XXXXXXXX)
cp "$cfg" "$backup"
changed=1
cat "$tmp/next" > "$cfg"
docker exec "$ids" cat /etc/caddy/Caddyfile | cmp -s - "$tmp/next"
docker exec "$ids" caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
echo "Game aktif secara lokal. Caddy dimuat ulang. Cadangan $backup"
for i in {1..12}; do
 if curl -fsS --max-time 5 --resolve "$domain:443:127.0.0.1" "https://$domain/" -o "$tmp/https" 2>/dev/null && cmp -s "$tmp/public" "$tmp/https"; then
  echo "HTTPS lokal terverifikasi untuk https://$domain/"
  exit 0
 fi
 sleep 5
done
echo "HTTPS belum terverifikasi. Periksa penerbitan sertifikat di log Caddy. Game tetap aktif secara lokal."
