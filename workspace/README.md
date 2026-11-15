# Pusat proyek Hermes

Baca `AGENTS.md` sebelum bekerja. Data proyek ada di folder `<nama-proyek>/`.
Gunakan `templates/` untuk metadata yang konsisten. `legacy-imports/` berisi
salinan file penting dari lokasi lama; tidak ada script impor yang otomatis
dijalankan dan waktu kejadian lama belum tentu diketahui.

Untuk proyek baru:

```bash
python3 /root/hermes-backup/project_workspace.py init nama-proyek --purpose 'Tujuan proyek'
```

Setiap sesi melanjutkan dari `HANDOFF.md`, bukan menebak keadaan dari nama file.
File rahasia disimpan terpisah, sementara metadata hanya menunjuk lokasinya.

Backup mencakup folder ini. Yang dapat dipulihkan di VPS baru adalah data yang
sudah masuk snapshot GitHub terverifikasi. Proses yang sedang berjalan tidak
dapat dipulihkan sebagai proses hidup; sesi berikutnya membaca checkpoint untuk
menentukan langkah lanjutan yang aman.
