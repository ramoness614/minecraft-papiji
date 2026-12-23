# Sea Monster Hunter

Game FPS blok dengan Jelajah, Vs Monster, dan Portal Pelangi. Python menangani akun pemain, daftar online, ban dan buka ban. Setiap pemain bermain di dunia sendiri. Progres dunia tersimpan di browser. Akun dan status ban tersimpan di SQLite.

## Password bersama

Atur `HUNTER_PLAY_PASSWORD` di lingkungan proses server atau di bagian environment layanan game pada Compose, lalu buat ulang container game. Untuk systemd, gunakan /etc/sea-monster-hunter.env dan mulai ulang layanan. Jika variabel kosong, hanya kode undangan yang diterima di halaman publik. Jangan simpan nilainya di Git.

Password bersama memberikan akses pemain. Admin tetap memakai port privat 8766. Pemain otomatis mendapat nama per profil browser melalui cookie. Ban untuk pemain bersama berlaku pada profil itu dan bisa dilewati dengan menghapus cookie atau berganti browser. Kode pemain individual yang sudah diterbitkan tetap berlaku.

## Menjalankan di komputer sendiri

Gunakan Python 3.10 atau lebih baru. Jalankan `python3 server.py` dari direktori ini atau `py -3 server.py` di Windows.

- Buka http://127.0.0.1:8766/ untuk Admin. Halaman lokal ini menampilkan kode pemilik. Jika belum dikonfigurasi, kode baru dibuat setiap kali proses dimulai.
- Masuk, tekan P, buat kode untuk setiap pemain dan salin kode tersebut saat muncul.
- Pemain membuka http://127.0.0.1:8765/ di komputer yang sama. Untuk LAN tepercaya, setel HUNTER_BIND ke alamat IP LAN komputer sebelum menjalankan server. Pemain mengganti 127.0.0.1 dengan alamat tersebut.
- Gunakan alamat server untuk bermain. Membuka game.html langsung tidak menjalankan API.

## VPS Linux dengan systemd dan Caddy

Tempatkan berkas proyek di /opt/minecraft-papiji. Pastikan Python 3 dan Caddy tersedia. Untuk memakai kode Admin lama, buat berkas konfigurasi privat di VPS. Tanpa berkas ini, server memakai kode acak.

```sh
sudo touch /etc/sea-monster-hunter.env
sudo chmod 600 /etc/sea-monster-hunter.env
sudoedit /etc/sea-monster-hunter.env
```

Isi dengan satu baris `HUNTER_ADMIN_CODE=GANTI_DENGAN_KODE_PRIBADI`. Simpan kode hanya di VPS.

```sh
cd /opt/minecraft-papiji
sudo install -m 644 hunter.service /etc/systemd/system/hunter.service
sudo systemctl daemon-reload
sudo systemctl enable --now hunter
sudo systemctl status hunter
```

Arahkan DNS domain ke VPS. Ganti game.example.com di Caddyfile.example dengan domain game dan gabungkan blok tersebut ke /etc/caddy/Caddyfile. Jalankan `sudo systemctl reload caddy`. Hanya port pemain 8765 yang diteruskan melalui HTTPS. Pertahankan alamat dengar 127.0.0.1 untuk kedua port di VPS.

Untuk mengakses Admin, jalankan perintah berikut di komputer pribadi dan biarkan sesi SSH terbuka.

```sh
ssh -N -L 127.0.0.1:8766:127.0.0.1:8766 pengguna@alamat-vps
```

Buka http://127.0.0.1:8766/ di komputer pribadi. Siapa pun dengan akses ke port lokal ini bisa melihat kode Admin. Jangan arahkan domain publik ke port 8766. Pemain memakai domain HTTPS.

Data akun layanan berada di /var/lib/sea-monster-hunter/players.sqlite. Untuk memindahkan data lama, hentikan kedua server sebelum menyalin database dan sesuaikan kepemilikan file dengan layanan. Cadangkan data sebelum pembaruan. Setelah memperbarui kode jalankan `sudo systemctl restart hunter`.

## Kontrol

WASD untuk bergerak, F menyerang atau menangkis, E aksi alternatif, T membuka Tas, P panel Admin, J jurnal, G portal, dan B mengganti kelompok blok. Di Jelajah, jalan lurus dari titik awal untuk melewati gerbang.

## Pengujian

Jalankan `python3 -m unittest`. Pengujian menggunakan database sementara dan port lokal acak.
