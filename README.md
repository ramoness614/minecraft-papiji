# Sea Monster Hunter

Satu server Python melayani halaman game, login dan WebSocket /live melalui Caddy. Maksimal 20 sesi game bersamaan termasuk Admin. Jalankan satu proses game per dunia.

## Portal dunia

Tekan G atau ketuk Portal untuk memilih antara Jelajah dan Bertarung di 20 portal. Dalam Jelajah, pemain tetap bertemu dan berbagi bangunan, tanpa serangan monster atau PvP. Masuk lewat gerbang fisik memulai mode Bertarung.

Di 19 portal awal tersedia tiga alat bertema per hari. Ikuti panah dan jarak di layar, lalu dekati cahaya emas untuk mengambilnya otomatis. Tekan T untuk membuka Inventaris ∞. Temuan terbaru muncul paling atas di bagian Alat portal. Setiap temuan baru punya identitas tetap berdasarkan portal, hari dan titik penemuan. Tas menampilkan 24 item per halaman tanpa batas slot. Tiga slot cepat hanya untuk memilih alat yang sedang dipakai. Jumlah kristal lokal ditampilkan terpisah. Jika pembaruan terlewat, game meminta salinan koleksi dari server. Koleksi lama tetap tersedia. Setiap pukul 00.00 WITA, tiga hadiah dan lokasinya berganti. Koleksi disimpan per akun di SQLite. Hadiah yang sudah diambil tidak muncul lagi. Bentuk dasar bisa muncul lagi dengan nama, warna dan atribut yang bervariasi. Tekan P untuk pulang.

Ada 57 desain per hari di 19 portal awal. Masing-masing portal memiliki tiga nama dan bentuk khas. Setiap relik menggabungkan satu kemampuan utama dan dua bonus portal. Nama edisi, tanggal WITA, dan ciri warna membedakan edisi harian dari desain yang sama. Tas menampilkan salinan ekstra dari tumpukan alat lama sebagai edisi Warisan tanpa mengubah data SQLite. Slot 7, 8, dan 9 membedakan relik berdasarkan portal dan identitas item, termasuk ketika jurus dasarnya sama.

Koleksi lama dari 19 portal tetap dipakai dengan gambar khusus di Tas, pratinjau karakter, dan tangan pemain. Pickaxe Arus menggali bidang 5×3. Pedang Spektrum menyapu monster 360°. Sekop Spektrum juga menggali 12 blok Pelangi. Sekop Embun Beku juga menggali batu dan blok Salju. Katana Embun Beku menangkis proyektil dari segala arah dalam radius 7 blok. Ketahanan alat portal dihitung terpisah dari Bedrock di browser.

Jalankan `node test_relics.cjs` untuk memeriksa perbedaan 57 desain dan kombinasi kemampuan, isi koleksi lama, serta penyimpanan tiga slot cepat.

Pulau utama memiliki 19 gerbang dunia dan satu gerbang Pelangi. Di Jelajah, gerbang berwarna membentuk lingkaran berjarak 12 blok dari titik awal. Gerbang Pelangi di jalur tengah tetap membuka Alam Prisma. Tekan P atau ketuk Pulang untuk langsung kembali ke titik awal Jelajah dari semua dunia portal, termasuk Alam Prisma. Progres tim tetap tersimpan.

Stormlands berada sebelum Kosmik dan dijaga Naga Halilintar. Tundra berada setelah Dunia Alien dan dijaga Raja Aurora.

Di dunia normal (Jelajah), buka Jurnal dengan J dan pilih **disorted rex** di barat, **mutant rex** di selatan atau **zombie rex** di timur titik awal. Ketiganya pasif dan bisa dikalahkan sekali per dunia. Progresnya terpisah dari Vs Monster dan portal.

Di Jelajah, tekan J dan pilih Kraken atau Titan Karang untuk menghadap laut utara pulau utama. Keduanya juga menutup urutan Vs Monster. Tim yang sudah menuntaskan 17 lawan lama cukup menghadapi dua lawan baru.

Setiap portal selain Portal Ajaib memiliki tiga gelombang lima monster dan satu boss dengan 600–900 HP. Serangan boss makin cepat ketika HP tersisa 300 atau kurang. Tekan J untuk mengarahkan kamera ke target. Teman bisa menyusul melalui menu Teman. Blok dan progres tiap dunia tersimpan terpisah di server. Setelah boss kalah, portal tetap tenang sampai ada pemain yang masuk dari area lain. Saat itu tiga gelombang dan boss dimulai lagi untuk semua pemain di portal tersebut. Bangunan dan progres pertarungan yang belum selesai tetap tersimpan. Aturan ini juga berlaku di Alam Prisma.

### Portal Ajaib

Tekan G lalu pilih Portal Ajaib, terpisah dari Hutan Ajaib. Dalam mode Jelajah, ikuti arah di layar untuk mengumpulkan 57 pusaka per hari, terdiri dari 19 keris, 19 tongkat kerajaan dan 19 medali. Pusaka juga dapat diambil saat bertarung. Koleksi berganti pukul 00.00 WITA dan semua temuan tetap ada di Tas.

Dalam mode Bertarung, tim menghadapi 4 gelombang berisi tiga monster. Setelah 12 monster kalah, Raja Mahkota muncul sendirian dengan 3.000 HP. Gelombang lama yang selesai tetap dihitung hingga 4, dengan progres parsial dibulatkan ke bawah sesuai proporsi. Progres dan HP musuh tersimpan di server. Setelah menang, keluar dan masuk kembali dalam mode Bertarung untuk mengulang.

Tekan T untuk memilih Pistol Roket atau Rudal. Pistol Roket bisa ditembakkan tiap 0,45 detik dengan radius 4 m dan 200 HP kerusakan pada bos. Untuk Rudal, bidik monster hingga namanya muncul lalu tekan F. Rudal mengikuti monster hingga 0,6 detik dan meledak dalam radius 12 m di posisi terakhir target (1.200 HP per bos). Jarak penguncian 36 m dan jeda tembak 2,4 detik. Kunci terlepas jika target kalah lebih dulu atau pemain pindah dunia.

Buka T dan pilih Bazooka untuk ledakan radius 10 m (750 HP per bos), Pedang Keys Keys Keys untuk serangan cepat ke depan (300 HP per raja), atau Palu Ajaib untuk serangan melingkar (500 HP per raja). Tekan F untuk menyerang dan P untuk pulang.

## Bermain bersama

- Login langsung membawa pemain ke pulau Jelajah yang sama. Gunakan ⌂ untuk memilih Vs Monster atau Portal Pelangi. Tiap area punya peta dan progres bersama.
- Di HP, ketuk **Chat** di bawah indikator HP, ketik pesan, lalu ketuk **Kirim** untuk kembali bermain.
- Tekan Enter untuk langsung mengetik chat, lalu Enter lagi untuk mengirim dan kembali bermain. Klik Teman untuk chat dan Susul. Admin juga bisa memakai Panggil. Posisi karakter, nama dan HP terlihat di area yang sama.
- Atur HUNTER_PANEL_CODE di konfigurasi privat server. Tekan A untuk panel Admin. Setiap kali panel dibuka, masukkan kode yang ditampilkan. Kode ini hanya konfirmasi antarmuka. Hak Admin tetap ditentukan oleh login server. PvP awalnya nonaktif dan kembali nonaktif saat server dimulai ulang. Dalam PvP, armor mengurangi kerusakan pemain sekitar separuh. Admin mulai dengan kekebalan aktif. Buka panel untuk terbang, membekukan monster di area sendiri, mengalahkan lawan, atau mengelola ban.
- Server menyimpan perubahan blok (hingga 60.000 koordinat per area), progres musuh dan HP boss di SQLite. Setelah 19 musuh Vs Monster kalah, tim kembali menjelajah tanpa respawn monster. Portal punya 15 musuh dan Raja Spektrum dengan lima lapisan perisai.
- Dunia bersama dimulai baru. Peta pribadi lama di browser tidak diimpor. Inventaris dan jurnal tetap lokal. Chat, posisi pemain dan sesi pertarungan aktif ada dalam memori. Chat tidak pribadi. Pemain tetap dapat terkena serangan saat membuka tas atau chat.
- Ditujukan untuk bermain santai. Server memeriksa sesi, peran, jarak dan jeda serangan. Gerakan, bidikan dan sebagian dampak serangan monster masih bergantung pada klien.
- Untuk VPS Rumahweb yang sudah terpasang, gunakan pembaru multiplayer. Skrip deploy-rumahweb.sh lama hanya untuk instalasi awal versi lama.

## Keinginan Admin

Masuk sebagai Admin, masuk ke dunia, lalu tekan **A** dan masukkan kode panel.

- **Munculkan** membuat rumah, menara, jembatan, piramida, pohon, atau satu blok dari bahan yang dipilih. Cari area lapang di depan karakter. Bangunan terlihat oleh tim dan tersimpan di dunia itu.
- **Batalkan terakhir** menghapus hasil terakhir pada sesi dan dunia yang sama selama bloknya belum diedit.
- **Jadi monster** mengubah tampilan menjadi salah satu dari 102 wujud (22 monster pulau utama dan 80 monster serta bos dari 20 portal). Cari berdasarkan nama monster, nama portal atau kata “bos”. Tinggi visual monster 10 blok dan bos 14 blok, disesuaikan dari dekat agar tetap terlihat. Kamera, ukuran tabrakan dan jangkauan serangan tetap seperti pemain biasa. Pemain lain melihat wujud baru secara langsung. Tekan **T** untuk melihat wujud sendiri atau pilih **Jadi manusia** di panel untuk kembali.
- **Enter** atau **Teman** membuka chat dunia. Ketik pesan bebas hingga 160 karakter. Nama monster dan nama Admin muncul di chat. Pemain sekitar juga melihat cuplikan pesan di atas monster selama 5,5 detik. Tombol “Tolong aku” dan “Aku melihatmu” langsung mengirim pesan.
- **Telan** atau **R** mengalahkan satu pemain yang dihadapi dalam jarak maksimal 4,5 m, meski memakai armor dan PvP biasa dimatikan. Hanya Admin dalam wujud monster yang bisa memakai kemampuan ini. Pemain dapat memilih **Main lagi** tanpa kehilangan akun atau inventaris.

## Login Admin dan Player

- Player hanya mengisi username unik (1–24 karakter, diawali huruf atau angka). Identitas diingat lewat cookie. Nama yang sudah terdaftar di browser lain tidak bisa diambil. Satu browser dapat memakai beberapa akun. Ban berlaku per username tanpa membedakan huruf besar dan kecil. Akun lain dan nama baru tetap dapat bermain di perangkat yang sama.
- Admin memakai username `admin` dan password dari `HUNTER_ADMIN_CODE`. Atur `HUNTER_PUBLIC_ADMIN=1` untuk mengizinkan login Admin dari situs publik. Tanpa password, login Admin dinonaktifkan. Jangan memasukkan password ke Git. Gunakan password unik dan panjang, terutama jika mengaktifkan akses publik.
- Kode undangan dan password Player versi lama sudah tidak digunakan.

## Menjalankan di komputer sendiri

Gunakan Python 3.10 atau lebih baru. Pasang dependensi dengan `python3 -m pip install -r requirements.txt` atau `py -3 -m pip install -r requirements.txt`. Jalankan `python3 server.py` dari direktori ini atau `py -3 server.py` di Windows.

- Untuk Admin lokal, setel HUNTER_ADMIN_CODE sebelum menjalankan server dan buka http://127.0.0.1:8766/. Tekan A setelah masuk untuk mengelola pemain.
- Pemain membuka http://127.0.0.1:8765/ di komputer yang sama. Untuk LAN tepercaya, setel HUNTER_BIND ke alamat IP LAN komputer sebelum menjalankan server. Pemain mengganti 127.0.0.1 dengan alamat tersebut.
- Gunakan alamat server untuk bermain. Membuka game.html langsung tidak menjalankan API.

## VPS Linux dengan systemd dan Caddy

Tempatkan berkas proyek di /opt/minecraft-papiji. Pastikan Python 3 dan Caddy tersedia. Untuk memakai kode Admin lama, buat berkas konfigurasi privat di VPS. Setel variabel Admin sesuai bagian Login di atas.

```sh
sudo touch /etc/sea-monster-hunter.env
sudo chmod 600 /etc/sea-monster-hunter.env
sudoedit /etc/sea-monster-hunter.env
```

Isi dengan `HUNTER_ADMIN_CODE=GANTI_DENGAN_KODE_PRIBADI`. Simpan kode hanya di VPS.

```sh
cd /opt/minecraft-papiji
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
sudo install -m 644 hunter.service /etc/systemd/system/hunter.service
sudo systemctl daemon-reload
sudo systemctl enable --now hunter
sudo systemctl status hunter
```

Arahkan DNS domain ke VPS. Ganti game.example.com di Caddyfile.example dengan domain game dan gabungkan blok tersebut ke /etc/caddy/Caddyfile. Jalankan `sudo systemctl reload caddy`. Hanya port pemain 8765 yang diteruskan melalui HTTPS. Pertahankan alamat dengar 127.0.0.1 untuk kedua port di VPS.

Untuk mengakses Admin melalui koneksi pribadi, jalankan perintah berikut di komputer pribadi dan biarkan sesi SSH terbuka.

```sh
ssh -N -L 127.0.0.1:8766:127.0.0.1:8766 pengguna@alamat-vps
```

Buka http://127.0.0.1:8766/ di komputer pribadi. Jangan arahkan domain publik ke port 8766. Pemain memakai domain HTTPS.

Data akun layanan berada di /var/lib/sea-monster-hunter/players.sqlite. Untuk memindahkan data lama, hentikan kedua server sebelum menyalin database dan sesuaikan kepemilikan file dengan layanan. Cadangkan data sebelum pembaruan. Setelah memperbarui kode jalankan `sudo systemctl restart hunter`.

## Kontrol

HP pulih 5 poin per detik mulai 3 detik setelah pemain terakhir kehilangan HP. Pemulihan berhenti pada 100 HP dan tidak menghidupkan pemain yang kalah.

Buka Tas dengan T untuk melihat karakter, HP, senjata slot aktif, dan Armor Pelangi. Ketuk helm, dada, celana, atau sepatu untuk mengubah satu bagian. Tombol Lepas Armor Pelangi dan Pasang Armor Pelangi mengatur satu set. Setiap bagian menyerap 25% dari kerusakan monster yang dapat ditahan. Set lengkap mengurangi kerusakan PvP hingga separuh. Pilihan armor tersimpan di browser dan terlihat oleh pemain lain.

Tombol panah ↑ ↓ ← → untuk bergerak, F menyerang atau menangkis, E aksi alternatif, T membuka Tas, P pulang dari portal, A panel Admin, J jurnal, G portal, dan B membuka koleksi blok. Semua pemain langsung mendapat 12 blok Pelangi, 4 blok dari masing-masing 19 dunia, dan 10 blok dasar tanpa batas. Pilih blok, arahkan ke permukaan lalu tekan E. Tombol 1–6 memilih blok di bilah cepat. Bangunan tersimpan per dunia. Di Jelajah, jalan lurus dari titik awal untuk melewati gerbang.

## Pengujian

Jalankan `python3 -m unittest`. Pengujian menggunakan database sementara dan port lokal acak.
