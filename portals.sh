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
step=2
echo "[2/5] Memeriksa paket dan mencadangkan data"
base=https://raw.githubusercontent.com/ramoness614/minecraft-papiji/f5286487d947c27dd3048a646a36518a9fbe8028
(
 cd "$backup/new"
 for f in "${files[@]}"; do
  curl -fSsL --retry 2 --max-time 45 "$base/$f" -o "$f"
 done
 sha256sum -c <<'CHECK'
94104d67ea5b0519f50f7d9e35eb45b80c6ce857224014ae10f9ff2e67e54b8f  game.html
7b638393e54dd94421012e19d339e2a2a7404e8376819c5a04b4c1fd4b99692e  server.py
0ae75d19c19a1a727c009592ea103d773efa443ff655765b8bfd354c6760331e  multiplayer.py
4405ca3620555386b6ad22b3c998866169c3405fad9fe18fada763fd6a794ba4  test_multi.py
289ae69cb9d69e158d5d4a047a11c7e3f71e6a25401f8742da421e5574cd183a  test_server.py
CHECK
)
dc exec -T game python -c 'import server,sqlite3,tempfile,sys,shutil; tmp=tempfile.TemporaryDirectory(dir="/data"); path=server.Path(tmp.name)/"copy.sqlite"; db=sqlite3.connect(path); sqlite3.connect(server.DB).backup(db); db.close(); shutil.copyfileobj(path.open("rb"),sys.stdout.buffer)' > "$backup/players.sqlite"
test -s "$backup/players.sqlite"
step=3
echo "[3/5] Menyiapkan versi baru dan menguji pertarungan ulang"
key=$(basename "$backup" | tr '[:upper:]' '[:lower:]')
base="local-hunter:$key-old"
next="local-hunter:$key-new"
docker tag "$old" "$base"
printf 'FROM %s\nCOPY --chown=10001:10001 game.html server.py multiplayer.py test_multi.py test_server.py /game/\n' "$base" > "$backup/new/Dockerfile"
docker build --pull=false --network=none -t "$next" "$backup/new"
docker run --rm --network none "$next" python -m unittest -v test_multi.LiveTest.test_portal_reentry test_multi.LiveTest.test_return_home_from_every_portal test_multi.LiveTest.test_portal_campaigns test_multi.LiveTest.test_delete_offline_only test_multi.LiveTest.test_http_fallback test_server.AccessTest
step=4
echo "[4/5] Mengaktifkan pertarungan ulang portal"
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
dc exec -T game python -c 'import server; from websockets.sync.client import connect; assert server.ADMIN_CODE and server.PUBLIC_ADMIN; ws=connect("ws://127.0.0.1:8765/live",origin="http://127.0.0.1:8765",open_timeout=5,close_timeout=1); assert ws.ping().wait(4); ws.close()'
trap - EXIT ERR
echo 'PORTAL SIAP DIULANG'
if curl -fsS --max-time 8 --resolve minecraft14.cloud:443:127.0.0.1 https://minecraft14.cloud/ -o "$backup/https" && cmp -s "$backup/new/game.html" "$backup/https";then
 echo 'HTTPS OK - Portal siap diulang'
else
 echo 'Halaman HTTPS belum terverifikasi. Kirim foto pesan ini jika login gagal.'
fi
