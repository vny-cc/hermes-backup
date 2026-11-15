# Pusat proyek lintas sesi Hermes

Folder data: **`/root/.hermes/projects/`**. Folder ini masuk backup terenkripsi
dan dipulihkan bersama data Hermes pada VPS pengganti.

Tujuannya: script, dependensi, hasil, evaluasi, resource dan langkah lanjutan
tersimpan di disk sehingga sesi berikutnya bisa melanjutkan dari catatan yang
jelas. Menyimpan checkpoint tidak memulihkan proses yang sudah mati sebagai
proses hidup; sesi berikutnya tetap perlu meninjau keadaan aktual.

## Apa yang sudah disiapkan

- `AGENTS.md`: aturan kerja dan penyimpanan yang harus dibaca oleh sesi proyek.
- `README.md`: pintu masuk pusat proyek.
- `PROJECTS.json`: indeks proyek lama dan lokasi handoff-nya.
- `RESOURCE-REVIEW.json`: kandidat file proxy/akun workspace yang perlu ditinjau.
  Nilai rahasia tidak dimasukkan ke indeks. Tanggal pemberian dan masa berlaku
  tetap unknown bila belum ada bukti.
- `templates/run.json`: metadata pelaksanaan, waktu hasil, output dan pengiriman.
- `templates/resource.json`: metadata pemberian resource, masa berlaku dan bukti
  pemeriksaan terakhir.
- `<nama-proyek>/HANDOFF.md`: keadaan terakhir dan tindakan lanjutan.

Aturan pusat dirujuk dari konfigurasi prompt Hermes dan `memories/USER.md`.
Perubahan ini dimuat pada awal sesi/agent yang membaca konfigurasi dan memori
baru; percakapan aktif yang sudah menyimpan prompt lama tidak otomatis berubah.
Untuk melanjutkan sesi aktif, minta Hermes membaca `AGENTS.md` pusat sebelum
melanjutkan dan menuliskan checkpoint. Kepatuhan ini berupa instruksi agent,
bukan pembatas filesystem yang memaksa setiap tool menulis ke satu folder.

## Proyek baru

```bash
python3 /root/hermes-backup/project_workspace.py init nama-proyek --purpose 'Tujuan proyek'
```

Struktur yang digunakan:

```text
/root/.hermes/projects/nama-proyek/
├── project.json
├── README.md
├── HANDOFF.md
├── scripts/
├── dependencies/
├── docs/LESSONS.md
├── runs/<run-id>/
├── outputs/<run-id>/
└── secrets/
```

`dependencies/` menyimpan versi runtime, requirements/lockfile, perintah
pemasangan dan kebutuhan layanan. Runtime, cache, `.venv` dan `node_modules`
dipasang ulang; file besarnya tidak perlu masuk backup.

## Catatan setiap run dan hasil

Gunakan run-id bertanggal UTC, contohnya `2026-11-15T140000Z`. Isi template run
dengan waktu mulai/selesai, status, ringkasan, script/dependensi yang digunakan,
referensi output TXT/JSON/CSV dan bukti validasi. Isi `harvested_at_utc` hanya
jika waktu hasilnya diketahui, bukan dari dugaan berdasarkan tanggal file.

Status pengiriman ke 9router dicatat terpisah. `stored` berarti ada konfirmasi
yang dapat diperiksa, bukan sekadar file hasil sudah dibuat. Simpan referensi
permintaan, waktu, jumlah yang diterima/gagal dan bukti; jangan menuliskan API
key mentah dalam metadata. Pencatatan ini tidak otomatis mengirim hasil.

Setelah perubahan penting dan sebelum mengakhiri pekerjaan, perbarui handoff:
apa yang sudah terbukti, apa yang gagal, apa yang belum diketahui, lokasi file,
dan tindakan berikutnya. `docs/LESSONS.md` mencatat observasi, penyebab atau
hipotesis, perubahan yang dicoba, hasil validasi dan kondisi yang perlu dicek
ulang agar sesi berikutnya tidak mengulangi kegagalan tanpa bukti baru.

## Proxy, kredensial dan akun workspace dari pengguna

Simpan nilai mentah di `secrets/` atau file privat terkait (direktori 0700,
file 0600). Metadata hanya menyimpan referensinya. Saat resource baru diterima,
agent diminta menanyakan waktu aktif/pemberian serta durasi/masa berlakunya.
Untuk akun workspace/GSuite, durasi akses yang dijanjikan juga perlu dicatat.

Jika durasi belum dijawab, status tetap `unknown`. `last_verified_at_utc` adalah
waktu pemeriksaan aktual dan berbeda dari waktu pemberian atau kedaluwarsa.
Tidak ada pemeriksaan kredensial, proxy atau akun yang otomatis dijalankan oleh
helper pengarsipan ini.

## Data lama yang masih digunakan proses aktif

Lokasi kerja `/root/farming` tetap dipertahankan. Sebelum setiap backup,
file penting dari lokasi itu disalin ke:

```text
/root/.hermes/projects/legacy-imports/farming/
```

Sumber penyalinan diatur oleh `legacy_sources` dalam
`/root/.config/hermes-backup/config.json`. Jika folder sumber tidak ada pada
VPS baru, penyalinan dilewati dan arsip impor yang sudah dipulihkan tetap ada.
Setelah proses lama selesai, migrasi script aktif dapat dilakukan terpisah
dengan pemeriksaan path/dependensi; helper ini tidak memindahkan folder kerja.

Yang disalin meliputi script/source umum, Markdown, TXT, JSON/JSONL, CSV,
YAML/TOML, manifest dependensi, lockfile, `.env` dan file `STATUS`. Cache,
dependensi terunduh, vendor, hasil build, Git metadata, symlink, screenshot,
HTML hasil tangkapan browser, dan log debug mentah tidak ikut impor. Database
SQLite di luar home Hermes juga belum termasuk impor ini.

Perubahan isi file lama disalin pada backup berikutnya. File sumber yang
dihapus tetap disimpan pada arsip impor dan ditandai `source_present: false`;
penghapusan sumber tidak merambat menjadi penghapusan arsip. Manifest
`IMPORT-MANIFEST.json` mencatat hash dan mtime file, tetapi tidak mengarang waktu
hasil, tanggal pemberian atau status pengiriman.

## Memastikan data sudah aman di GitHub

```bash
systemctl start hermes-backup.service
systemctl show hermes-backup.service -p Result -p ExecMainStatus
cat /root/.local/state/hermes-backup/last-success.json
```

Backup harus sukses dan timestamp harus maju setelah perubahan penting.
File yang baru disimpan sesudah snapshot terakhir belum terlindungi oleh
snapshot itu. Repo Git hanya menyimpan kode/template/panduan; isi proyek dan
rahasia masuk aset release terenkripsi, bukan commit plaintext.
