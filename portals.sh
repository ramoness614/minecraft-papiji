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
base=https://raw.githubusercontent.com/ramoness614/minecraft-papiji/202b04a74442c21bb23d057923a8181cda443c0c
(
 cd "$backup/new"
 for f in "${files[@]}"; do
  curl -fSsL --retry 2 --max-time 45 "$base/$f" -o "$f"
 done
 sha256sum -c <<'CHECK'
346c749b93103c7e228c6da6759158b2e081b583d46ece9c722c104ea2c52369  game.html
70b0f3868ad60d977551efafc43e93f054a6f4821a0c6fc0d158037ea1cf282c  server.py
826f58b2d67698f7cb099a76ab320d9649a6f97053f9209f7ed0a6fbc3936012  multiplayer.py
fce00a366e2584cb21a1b87bdc34e04ea040eac9cbc3df0bc51e32b87c71352f  test_multi.py
fa8c99ff870b6ee7ccee58bd1244341015dec9568899dc6e2946dfdc543d415a  test_server.py
CHECK
)
dc exec -T game python -c 'import server,sqlite3,tempfile,sys,shutil; tmp=tempfile.TemporaryDirectory(dir="/data"); path=server.Path(tmp.name)/"copy.sqlite"; db=sqlite3.connect(path); sqlite3.connect(server.DB).backup(db); db.close(); shutil.copyfileobj(path.open("rb"),sys.stdout.buffer)' > "$backup/players.sqlite"
test -s "$backup/players.sqlite"
step=3
echo "[3/5] Menyiapkan versi baru dan menguji 16 portal"
key=$(basename "$backup" | tr '[:upper:]' '[:lower:]')
base="local-hunter:$key-old"
next="local-hunter:$key-new"
docker tag "$old" "$base"
printf 'FROM %s\nCOPY --chown=10001:10001 game.html server.py multiplayer.py test_multi.py test_server.py /game/\n' "$base" > "$backup/new/Dockerfile"
docker build --pull=false --network=none -t "$next" "$backup/new"
docker run --rm --network none "$next" python -m unittest -v test_multi.LiveTest.test_portal_campaigns test_multi.LiveTest.test_delete_offline_only test_multi.LiveTest.test_http_fallback test_server.AccessTest.test_player_and_admin
step=4
echo "[4/5] Mengaktifkan 16 portal"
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
echo '16 PORTAL SIAP DI SERVER'
if curl -fsS --max-time 8 --resolve minecraft14.cloud:443:127.0.0.1 https://minecraft14.cloud/ -o "$backup/https" && cmp -s "$backup/new/game.html" "$backup/https";then
 echo 'HTTPS OK - 16 portal aktif'
else
 echo 'Halaman HTTPS belum terverifikasi. Kirim foto pesan ini jika portal belum muncul.'
fi
