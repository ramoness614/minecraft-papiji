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
base=https://raw.githubusercontent.com/ramoness614/minecraft-papiji/1385293a227520c74dbd7613f46a3387916b4571
(
 cd "$backup/new"
 for f in "${files[@]}"; do
  curl -fSsL --retry 2 --max-time 45 "$base/$f" -o "$f"
 done
 sha256sum -c <<'CHECK'
1dd5f5224a7b04d561df797781286790efd1342e02c9048fd4d7e1fba44f2065  game.html
4b47da0ded2e7b3876ea9464d3b59d5e7e9c8f70c9c805ddcb0eccaca09c5e7f  server.py
ff17cf0fea10a5c8afdbed14da93710536e7f041f1799eed479540d7f676bbd1  multiplayer.py
e3e310f31117452fb36cd8072970778fdcec41a17a70fcf34b77d2723a010a6a  test_multi.py
1bfa2cbeebffc398bb06610d474b88d2391bf5b533d6aa11709a029e12b09bb2  test_server.py
CHECK
)
dc exec -T game python -c 'import server,sqlite3,tempfile,sys,shutil; tmp=tempfile.TemporaryDirectory(dir="/data"); path=server.Path(tmp.name)/"copy.sqlite"; db=sqlite3.connect(path); sqlite3.connect(server.DB).backup(db); db.close(); shutil.copyfileobj(path.open("rb"),sys.stdout.buffer)' > "$backup/players.sqlite"
test -s "$backup/players.sqlite"
step=3
echo "[3/5] Menyiapkan versi baru dan menguji relik unik"
key=$(basename "$backup" | tr '[:upper:]' '[:lower:]')
base="local-hunter:$key-old"
next="local-hunter:$key-new"
docker tag "$old" "$base"
printf 'FROM %s\nCOPY --chown=10001:10001 game.html server.py multiplayer.py test_multi.py test_server.py /game/\n' "$base" > "$backup/new/Dockerfile"
docker build --pull=false --network=none -t "$next" "$backup/new"
docker run --rm --network none "$next" python -m unittest -v test_multi.LiveTest.test_royal_migration test_multi.LiveTest.test_ocean_giants test_multi.LiveTest.test_team_victory test_multi.LiveTest.test_admin_build test_multi.LiveTest.test_monster_chat test_multi.LiveTest.test_normal_rex test_multi.LiveTest.test_monster_admin test_multi.LiveTest.test_rocket_missile test_multi.LiveTest.test_royal_campaign test_multi.LiveTest.test_unique_relics test_multi.LiveTest.test_regeneration test_multi.LiveTest.test_infinite_bag test_multi.LiveTest.test_rainbow_armor test_multi.LiveTest.test_daily_exploration test_multi.LiveTest.test_shared_portal_blocks test_multi.LiveTest.test_portal_reentry test_multi.LiveTest.test_return_home_from_every_portal test_multi.LiveTest.test_portal_campaigns test_multi.LiveTest.test_delete_offline_only test_multi.LiveTest.test_http_fallback test_server.AccessTest
step=4
echo "[4/5] Mengaktifkan tiga Rex di dunia normal"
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
echo 'INVENTARIS SIAP'
if curl -fsS --max-time 8 --resolve minecraft14.cloud:443:127.0.0.1 https://minecraft14.cloud/ -o "$backup/https" && cmp -s "$backup/new/game.html" "$backup/https";then
 echo 'HTTPS OK - tiga Rex di dunia normal aktif'
else
 echo 'Halaman HTTPS belum terverifikasi. Kirim foto pesan ini jika login gagal.'
fi
