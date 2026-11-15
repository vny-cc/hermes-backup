# Panduan Hermes: backup, VPS baru, dan Herdr

Panduan pribadi untuk akun **vny-cc**. Simpan tautan halaman ini di laptop.
**Isi kunci pemulihan tidak dicantumkan dalam dokumentasi atau GitHub.**

## Ringkasan tempat penyimpanan

| Komponen | Lokasi / fungsi |
| --- | --- |
| Repo mod publik | https://github.com/vny-cc/exsala-hermes-mod |
| Repo backup privat | https://github.com/vny-cc/hermes-backup |
| Snapshot terenkripsi | https://github.com/vny-cc/hermes-backup/releases |
| Kunci privat pada VPS | `/root/.config/hermes-backup/identity.txt` |
| Konfigurasi backup pada VPS | `/root/.config/hermes-backup/config.json` |
| Status backup terakhir | `/root/.local/state/hermes-backup/last-success.json` |

Simpan **salinan `identity.txt` di laptop atau password manager**, bukan hanya
di VPS. Tanpa kunci tersebut, snapshot terenkripsi tidak dapat dibuka jika VPS
hilang. File `recipients.txt` di repo hanya kunci publik untuk enkripsi; file itu
tidak bisa menggantikan `identity.txt` untuk dekripsi.

## Pemulihan instan pada VPS pengganti

### Yang perlu disiapkan

- VPS **Ubuntu/Debian baru**, login sebagai **root**, dengan systemd dan akses
  internet. Gunakan terminal SSH interaktif, bukan terminal Codespaces.
- Akses akun GitHub yang dapat membaca repo privat `vny-cc/hermes-backup`.
- File `identity.txt` yang disimpan di laptop.
- Gateway pada VPS lama sudah berhenti jika VPS lama masih dapat diakses,
  supaya jadwal cron dan koneksi bot yang dipulihkan tidak berjalan ganda.

### Jalankan satu perintah ini

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/vny-cc/exsala-hermes-mod/50d5cb785a0a42c1d62bc456bb6f8710066ced4f/bootstrap-vps.sh)
```

Tautan menggunakan commit tetap, sehingga tidak bergantung pada nama branch
atau apakah PR bootstrap sudah di-merge. Jangan masukkan kunci privat dalam
perintah tersebut.

Jika `curl` belum tersedia pada VPS baru, pasang terlebih dahulu:

```bash
apt-get update && apt-get install -y curl ca-certificates
```

### Dua interaksi yang perlu dilakukan

1. **Login GitHub:** terminal menampilkan kode perangkat. Buka
   https://github.com/login/device pada browser laptop/HP, masukkan kode yang
   sedang ditampilkan, lalu setujui akses GitHub CLI. Kode lama dari percakapan
   sebelumnya tidak digunakan lagi.
2. **Masukkan kunci pemulihan:** saat diminta di pane Herdr, buka file
   `identity.txt` di laptop lalu tempel **hanya satu baris yang dimulai dengan
   `AGE-SECRET-KEY-`**, kemudian Enter. Jangan tempel baris komentar `#`.
   Input disembunyikan, jadi karakter tidak terlihat saat ditempel.

Setelah itu script menjalankan urutan berikut:

1. Memasang dependensi dan Herdr, kemudian membuka pane pemulihan.
2. Memilih snapshot lengkap terbaru dari repo privat.
3. Mengunduh, mendekripsi, memverifikasi hash file dan integritas SQLite.
4. Memasang commit Hermes yang tercatat dalam snapshot tersebut.
5. Menerapkan patch source lokal yang tersimpan dalam snapshot.
6. Memulihkan konfigurasi, kredensial, memori, skills, sesi dan data Hermes.
7. Memasang integrasi Hermes untuk Herdr dan menyalakan gateway systemd.
8. Mengaktifkan backup setiap 15 menit dan memeriksa satu backup pertama.
9. Membuka Hermes setelah pemeriksaan berhasil.

**Jangan jalankan bootstrap pada VPS aktif yang sudah berisi konfigurasi
Hermes.** Script memang menolak menimpa konfigurasi yang sudah ada.

## Masuk lagi setelah terminal atau SSH ditutup

Pada VPS yang sudah selesai dipulihkan:

```bash
hermes-herdr
```

Jika perintah belum terbaca oleh shell login:

```bash
/root/.local/bin/hermes-herdr
```

Herdr mempertahankan proses pane saat koneksi SSH terputus; VPS tetap harus
hidup. Gateway dan timer backup dipasang sebagai layanan systemd pada VPS
pengganti. Mematikan atau kehilangan VPS menghentikan proses yang ada di VPS
itu, tetapi tidak menghapus snapshot yang telah berhasil diunggah ke GitHub.

## Memeriksa hasil pemulihan

Pada VPS pengganti setelah script selesai:

```bash
cat /root/.config/hermes-backup/recovery-ready.json
systemctl status hermes-gateway.service --no-pager
systemctl list-timers hermes-backup.timer --no-pager
cat /root/.local/state/hermes-backup/last-success.json
```

`recovery-ready.json` mencatat snapshot dan commit sumber yang dipulihkan.
`last-success.json` mencatat waktu sukses, tag, jumlah file, ukuran terenkripsi,
dan checksum. File status lama bukan bukti bahwa backup terbaru masih sehat:
periksa timestamp dan hasil layanan juga.

## Backup otomatis: jadwal dan pengecekan

Backup berjalan **setiap 15 menit**, pada menit **00, 15, 30, dan 45**. Jadwal
ini berjalan di VPS, bukan di Codespace atau laptop.

Retensi setelah backup baru berhasil diunggah dan diunduh ulang untuk
verifikasi checksum:

| Umur snapshot | Yang dipertahankan |
| --- | --- |
| Kurang dari 24 jam | Semua snapshot |
| 24 jam sampai kurang dari 30 hari | Yang terbaru per tanggal UTC |
| 30 sampai kurang dari 365 hari | Yang terbaru per bulan UTC |
| 365 hari atau lebih | Dihapus, kecuali snapshot aktif terbaru yang terverifikasi |

Upload/verifikasi gagal tidak menjalankan penghapusan retensi. Release yang
tidak dikenali sebagai snapshot buatan script ini tidak ikut dihapus.

Jalankan backup sekarang:

```bash
systemctl start hermes-backup.service
```

Periksa timer, hasil proses, dan log:

```bash
systemctl is-enabled hermes-backup.timer
systemctl list-timers hermes-backup.timer --no-pager
systemctl show hermes-backup.service -p Result -p ExecMainStatus
journalctl -u hermes-backup.service -n 30 --no-pager
```

Layanan backup bertipe sekali jalan. Status `inactive` setelah selesai adalah
normal; lihat `Result=success`, `ExecMainStatus=0`, dan waktu backup terbaru.
Timer harus tetap enabled dan memiliki jadwal berikutnya.

## Peran Codespaces

Codespaces dipakai untuk membuka repo dan melakukan pemulihan ke direktori
sementara. Backup rutin tidak bergantung pada Codespace yang terus menyala.
Menutup Codespace tidak menghentikan timer di VPS. Bootstrap pemulihan VPS
tidak ditujukan untuk dijalankan dalam Codespace.

Untuk memeriksa isi snapshot tanpa menimpa Hermes, ikuti bagian
[pemulihan bertahap dalam README](README.md#open-and-restore-in-github-codespaces).

## Jika terjadi error

| Gejala | Tindakan |
| --- | --- |
| Kode login perangkat kedaluwarsa | Mulai login GitHub lagi dan gunakan kode yang baru ditampilkan |
| Repo privat tidak terbaca / HTTP 404 | Periksa `gh auth status` dan login akun yang punya akses repo |
| Kunci tidak cocok | Gunakan `identity.txt` untuk repo ini; tempel hanya baris kunci privat |
| Konfigurasi Hermes sudah ada | Berhenti; gunakan VPS kosong. Jangan menghapus data lama hanya agar pemeriksaan lolos |
| Instalasi terhenti setelah membuat konfigurasi | Simpan pesan error; jangan mengulang bootstrap secara buta. Staging ada di `/root/.local/state/hermes-recovery/restored` jika belum dibersihkan setelah sukses |
| Backup gagal | Periksa log systemd, koneksi internet, ruang disk dan login GitHub; waktu sukses terakhir harus kembali maju setelah diperbaiki |
| Login Herdr terbuka tetapi provider menolak API | Periksa masa berlaku dan akses kredensial provider yang dipulihkan; restore file tidak memperbarui token yang kedaluwarsa |

## Batas pemulihan saat ini

Yang dipulihkan adalah data yang benar-benar terdapat dalam backup Hermes,
termasuk database, cron, konfigurasi, skills dan patch source yang terlacak Git.
Folder proyek di luar cakupan itu, contohnya `/root/farming`, file source yang
belum masuk pemilihan impor, serta tata letak/pane Herdr lama belum sepenuhnya
dicadangkan. Sejak pusat proyek ditambahkan, file penting terpilih dari
`/root/farming` disalin ke `projects/legacy-imports/farming/` dan ikut snapshot.
Pemulihan mengembalikan arsip itu di folder pusat, bukan menciptakan ulang
proses atau path kerja lama. Lihat [panduan pusat proyek](PANDUAN-PROYEK.md).
Dependensi besar dipasang ulang, bukan diambil dari snapshot.

Pengujian mencakup backup dan restore nyata ke staging, tes pemeriksaan file
dan SQLite, serta alur installer dengan perintah instalasi pengganti. **Instalasi
penuh pada VPS kosong terpisah belum diuji.** Panduan ini tidak menyatakan bahwa
semua kredensial atau layanan eksternal pasti tetap berlaku setelah restore.
