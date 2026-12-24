#!/bin/bash
set -Eeuo pipefail
umask 077
step=1
trap 'echo "GAGAL tahap $step pada baris $LINENO. Kirim foto pesan di atas."' ERR
echo "[1/5] Memeriksa server game"
cd /opt/sea-monster-hunter
exec 9>/run/lock/sea-monster-install.lock
flock -n 9
dc(){ docker compose -p sea-monster-hunter -f compose.yaml "$@"; }
id=$(dc ps -q game)
test -n "$id"
old=$(docker inspect -f '{{.Image}}' "$id")
tag=$(docker inspect -f '{{.Config.Image}}' "$id")
case "$tag" in sea-monster-hunter-game|sea-monster-hunter-game:latest|sea-monster-hunter_game|sea-monster-hunter_game:latest) ;; *) echo "Nama image game berbeda. Update dibatalkan."; exit 1;; esac
backup=$(mktemp -d /opt/hunter-portals-XXXXXXXX)
echo "Cadangan $backup"
mkdir "$backup/new" "$backup/old"
files=(game.html server.py multiplayer.py test_multi.py test_server.py)
cp -p "${files[@]}" "$backup/old/"
cp -p compose.yaml "$backup/old/"
if grep -Eq '^      HUNTER_PANEL_CODE: "[0-9]{4}"$' compose.yaml;then
 cp compose.yaml "$backup/compose.yaml"
else
read -r -s -p "Masukkan kode panel Admin (4 angka) lalu tekan Enter: " panel
echo
if ! [[ "$panel" =~ ^[0-9]{4}$ ]];then echo "Kode harus 4 angka. Pembaruan dibatalkan.";exit 1;fi
grep -q '^      HUNTER_BIND:' compose.yaml
while IFS= read -r line || [[ -n "$line" ]];do
 case "$line" in
  '      HUNTER_PANEL_CODE:'*) continue;;
  '      HUNTER_BIND:'*) printf '      HUNTER_PANEL_CODE: "%s"\n' "$panel";;
 esac
 printf '%s\n' "$line"
done < compose.yaml > "$backup/compose.yaml"
unset panel
fi
step=2
echo "[2/5] Memeriksa paket dan mencadangkan data"
base=https://raw.githubusercontent.com/ramoness614/minecraft-papiji/57ec22a7c40aa66fa7af06270086630387c9a97c
(
 cd "$backup/new"
 for f in "${files[@]}"; do
  curl -fSsL --retry 2 --max-time 45 "$base/$f" -o "$f"
 done
 sha256sum -c <<'CHECK'
366898c649391c2d5871eddf34cd02d52c0ba46e65e41fbcf38bc00a0c5b5ec6  game.html
095ce6297518bf625fcbd2cfba71f5bf4ec9ae61aa9f0bea1d6f27accf3f157f  server.py
8bd6f079185a0dbb72a74c238b3a6af8ad0203bbf0b6def0012420e4cf59a100  multiplayer.py
19baf40dc2c6a26883d4d449a40e05f8bdd36f0e889b01b1dbcb0fd154e564f8  test_multi.py
1bfa2cbeebffc398bb06610d474b88d2391bf5b533d6aa11709a029e12b09bb2  test_server.py
CHECK
)
dc exec -T game python -c 'import server,sqlite3,tempfile,sys,shutil; tmp=tempfile.TemporaryDirectory(dir="/data"); path=server.Path(tmp.name)/"copy.sqlite"; db=sqlite3.connect(path); sqlite3.connect(server.DB).backup(db); db.close(); shutil.copyfileobj(path.open("rb"),sys.stdout.buffer)' > "$backup/players.sqlite"
test -s "$backup/players.sqlite"
step=3
echo "[3/5] Menyiapkan versi baru dan menguji 18 dunia"
key=$(basename "$backup" | tr '[:upper:]' '[:lower:]')
base="local-hunter:$key-old"
next="local-hunter:$key-new"
docker tag "$old" "$base"
printf 'FROM %s\nCOPY --chown=10001:10001 game.html server.py multiplayer.py test_multi.py test_server.py /game/\n' "$base" > "$backup/new/Dockerfile"
docker build --pull=false --network=none -t "$next" "$backup/new"
docker run --rm --network none "$next" python -m unittest -v test_multi.LiveTest.test_portal_reentry test_multi.LiveTest.test_return_home_from_every_portal test_multi.LiveTest.test_portal_campaigns test_multi.LiveTest.test_delete_offline_only test_multi.LiveTest.test_http_fallback test_server.AccessTest
step=4
echo "[4/5] Mengaktifkan Stormlands dan Tundra"
restore(){
 result=$?
 trap - ERR EXIT
 if (( result ));then
  echo "Gagal tahap $step. Memulihkan versi sebelumnya."
  cp -p "$backup/old/"* .
  docker tag "$base" "$tag"
  dc up -d --no-build --no-deps --force-recreate game
 fi
 exit "$result"
}
trap restore EXIT
install -m 600 "$backup/compose.yaml" compose.yaml
dc config -q
for f in "${files[@]}";do cp "$backup/new/$f" "$f";done
docker tag "$next" "$tag"
dc up -d --no-build --no-deps --force-recreate game
step=5
echo "[5/5] Memeriksa halaman dan koneksi"
ok=0
for n in {1..20};do
 if curl -fsS --max-time 4 http://127.0.0.1:8765/ -o "$backup/check" 2>/dev/null && cmp -s "$backup/new/game.html" "$backup/check";then ok=1;break;fi
 sleep 1
done
test "$ok" = 1
dc exec -T game python -c 'import server; from websockets.sync.client import connect; assert server.ADMIN_CODE and server.PUBLIC_ADMIN and server.PANEL_CODE; ws=connect("ws://127.0.0.1:8765/live",origin="http://127.0.0.1:8765",open_timeout=5,close_timeout=1); assert ws.ping().wait(4); ws.close()'
trap - EXIT ERR
echo '18 DUNIA SIAP'
if curl -fsS --max-time 8 --resolve minecraft14.cloud:443:127.0.0.1 https://minecraft14.cloud/ -o "$backup/https" && cmp -s "$backup/new/game.html" "$backup/https";then
 echo 'HTTPS OK - Stormlands dan Tundra aktif'
else
 echo 'Halaman HTTPS belum terverifikasi. Kirim foto pesan ini jika login gagal.'
fi
