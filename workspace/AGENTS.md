# Aturan penyimpanan proyek Hermes

Folder pusat: `/root/.hermes/projects/`. Aturan ini berlaku untuk pekerjaan
proyek, script, hasil, dependensi, sumber daya dan dokumentasi lintas sesi.

## Awal sesi dan sebelum melanjutkan proyek

1. Baca `README.md` pusat, lalu `HANDOFF.md`, `project.json` dan catatan evaluasi
   proyek terkait. Jangan mengandalkan ingatan percakapan saja.
2. Cari proyek dan hasil yang sudah ada sebelum membuat ulang atau menjalankan
   langkah yang sama. Baca bukti kegagalan, perbaikan dan validasi sebelumnya.
3. Untuk data lama, baca `legacy-imports/farming/IMPORT-MANIFEST.json`. Salinan
   impor adalah arsip, bukan bukti bahwa proses atau hasil lama masih valid.
   Proses lama tetap memakai lokasi aslinya sampai migrasi disetujui.

## Struktur proyek baru

Buat `/root/.hermes/projects/<nama-proyek>/`, dengan:

- `project.json`: tujuan, status, tanggal dibuat, referensi run terakhir.
- `README.md`: cara kerja dan langkah menjalankan yang dapat direproduksi.
- `HANDOFF.md`: status nyata, hasil terverifikasi, kendala dan langkah berikut.
- `scripts/`: script utama dan seluruh script pendukung buatan sendiri.
- `dependencies/`: versi runtime, manifest, lockfile, perintah pemasangan,
  layanan eksternal dan nama variabel konfigurasi yang dibutuhkan.
- `docs/LESSONS.md`: observasi, bukti, penyebab, perbaikan dan hasil pengujian.
- `runs/<run-id>/`: metadata setiap pelaksanaan, checkpoint dan bukti penting.
- `outputs/<run-id>/`: hasil TXT/JSON/CSV sesuai run terkait.
- `secrets/`: kredensial dan proxy mentah, terpisah dari catatan umum.

Helper: `python3 /root/hermes-backup/project_workspace.py init <nama-proyek>
--purpose 'tujuan proyek'`. Nama proyek memakai huruf kecil, angka, `_` atau `-`.

## Checkpoint dan hasil

- Catat perubahan penting segera: script dibuat/diubah, dependensi ditambahkan,
  run dimulai/berakhir, hasil dihasilkan, evaluasi selesai atau pengiriman hasil.
- Gunakan waktu ISO 8601 berzona UTC. Contoh run-id:
  `2026-11-15T140000Z`. Untuk tampilan lokal, tulis zona waktu secara eksplisit.
- Setiap run menyimpan `started_at_utc`, `finished_at_utc`, status, ringkasan,
  jumlah hasil jika diketahui, lokasi output, dependensi dan bukti validasi.
- Bedakan `running`, `completed`, `partial`, `failed`, `stopped` dan `unknown`.
  File sudah ada tidak berarti run sukses. `mtime` file bukan tanggal hasil.
- Jika hasil disebut "harvest", catat waktu hasil itu benar-benar terverifikasi
  sebagai `harvested_at_utc`; biarkan null jika belum diketahui.
- Sebelum menyatakan pekerjaan selesai, tulis hasil ke disk dan perbarui
  `HANDOFF.md` serta `project.json`. Tulis langkah berikut yang konkret.

## Catatan pengiriman ke 9router atau tujuan lain

- Catatan pengiriman menyertakan target, run-id, waktu, jumlah diharapkan,
  jumlah diterima/gagal jika diketahui, request/reference ID dan lokasi bukti.
- Status awal `not_requested`, `pending` atau `unknown`. Pakai `stored` hanya
  bila ada konfirmasi yang dapat diperiksa. Kegagalan harus tetap tercatat.
- Sebelum mengirim ulang, periksa bukti pengiriman dan status pada tujuan untuk
  menghindari duplikasi. Menulis catatan tidak berarti melakukan pengiriman.
- Jangan menaruh API key, password, bearer token atau proxy berkredensial dalam
  dokumen umum; simpan nilai mentah di `secrets/` atau output privat yang relevan
  dan gunakan referensi path dalam metadata.

## Sumber daya dari pengguna: proxy, akun workspace, kredensial

- Saat sumber daya diberikan, catat `received_at_utc`, jenis, label asal,
  `secret_ref`, tujuan penggunaan dan `expires_at_utc` jika diketahui.
- Tanyakan masa berlaku/durasi kepada pengguna saat menerima resource baru:
  kapan mulai aktif, sampai kapan atau berapa lama berlaku. Untuk akun workspace
  / GSuite, tanyakan juga durasi akses yang dijanjikan. Jangan meminta pengguna
  mengirim ulang nilai rahasia yang sudah tersimpan.
- Jika belum ada jawaban, set `validity_status: unknown`; jangan mengarang
  masa berlaku atau mengklaim resource masih sehat.
- Pisahkan tanggal pemberian, tanggal kedaluwarsa dan `last_verified_at_utc`.
  Status `active` membutuhkan bukti pemeriksaan pada waktu yang tercatat.
- Direktori privat 0700, file rahasia 0600. Jangan commit nilai rahasia ke Git,
  memasukkannya ke perintah shell yang tersimpan, atau menampilkannya dalam chat.

## Evaluasi lintas sesi

Setiap temuan dicatat dengan tanggal, observasi, referensi bukti, dugaan/penyebab,
perubahan yang dicoba, hasil validasi dan kapan perlu diperiksa ulang. Bedakan
fakta teruji dari hipotesis. Catat batas layanan dan dependensi yang relevan agar
sesi berikutnya tidak mengulang percobaan gagal tanpa alasan atau bukti baru.

## Backup dan proses yang sedang berjalan

- Folder pusat ikut snapshot terenkripsi setiap 15 menit. Menyimpan file ke disk
  tidak sama dengan berhasil diunggah: periksa `last-success.json` bila dibutuhkan.
- Jangan mengubah, memindahkan atau menghapus direktori kerja proses yang masih
  berjalan hanya demi merapikan struktur. Gunakan impor salinan sementara.
- Jangan menghapus salinan lama atau mengeksekusi script impor secara otomatis.
- Cache, `.venv`, `node_modules`, build, log debug mentah dan dependensi yang bisa
  dipasang ulang tidak perlu dicadangkan. Bukti penting dan checkpoint harus
  disalin ke `runs/` atau `docs/`, bukan dibiarkan hanya dalam folder `logs/`.
