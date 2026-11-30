# Panduan (Bahasa Indonesia)

README utama sengaja ditulis dalam bahasa Inggris karena reviewer di Keppel (Singapura) dan perusahaan regional membaca dalam bahasa Inggris. File ini berisi urutan pengerjaan, cara menjelaskan proyek ini saat interview, dan contoh bullet untuk CV.

## Urutan pengerjaan (± 1–2 minggu)

| Hari | Kerjakan | Selesai kalau |
|---|---|---|
| 1 | `make install && make demo && make test`, lalu baca kodenya dari `ingestion/cli.py` | 71 node dbt PASS, 14 pytest PASS |
| 1 | Push ke GitHub (repo public), ganti `<your-username>` di badge README | CI hijau |
| 2 | Daftar API key Ember + EIA, isi `.env`, `make backfill load transform` | Data asli masuk DuckDB |
| 3 | Buat akun AWS baru + bucket S3 `ap-southeast-1` + IAM user (policy di `infra/aws/`) | File NDJSON muncul di S3 |
| 4 | **Baru sekarang** daftar Snowflake trial (30 hari mulai berjalan), jalankan `setup.sql` | `list @s3_raw_stage/ember/;` menampilkan file |
| 4 | `WAREHOUSE_TARGET=snowflake make load` lalu `DBT_TARGET=prod make transform` | Semua tes PASS di Snowflake |
| 5 | Isi Secrets/Variables GitHub, jalankan workflow `pipeline` mode backfill | Run hijau, cron aktif |
| 6+ | Buat dashboard kecil + tulis 1 insight singkat dari data asli | Ada screenshot/temuan untuk dipamerkan |

Tips: daftar Snowflake paling akhir supaya 30 hari trial tidak habis untuk setup. Setelah trial selesai, set variable `WAREHOUSE_TARGET=duckdb` supaya cron tetap jalan gratis.

## Kalau ada yang error

- **`No matching distribution found for dbt-core~=1.11.0`**: Python bawaan macOS masih 3.9, padahal proyek ini butuh ≥ 3.11. Pakai `uv venv -p 3.12 .venv && source .venv/bin/activate`.
- **`Failed to build cryptography` (Mac Intel)**: versi terbaru belum punya wheel untuk x86_64. Pakai `uv pip install --only-binary cryptography -r requirements-dev.txt`.

- **`ember ... schema drift`**: nama field API berubah. Cek respons asli, lalu update `REQUIRED_FIELDS` dan `loaders/contracts.py`.
- **EIA `HTTP 400` untuk satu series**: cek route/series dengan `curl "https://api.eia.gov/v2/natural-gas/pri/fut/facet/series?api_key=..."`.
- **Snowflake `Insufficient privileges`**: jalankan ulang bagian GRANT di `setup.sql`.
- **`COPY INTO` 0 file**: cek `storage_allowed_locations` dan trust policy IAM (ExternalId harus sama persis dengan hasil `DESC INTEGRATION`).
- **Tes `relationships ... fuel_types` WARN**: Ember menambah seri bahan bakar baru. Tambahkan ke `seeds/fuel_types.csv`.

## Cara menjelaskan di interview (± 2 menit)

1. **Masalah bisnis.** "Perusahaan pembangkit listrik berbasis gas seperti Keppel dan kontraktor EPCIC migas seperti Timas sama-sama perlu memantau dua hal: seberapa besar porsi gas di grid ASEAN dan bagaimana harga minyak & gas bergerak. Datanya publik tapi tersebar, formatnya beda-beda, dan sering direvisi."
2. **Arsitektur.** "Polanya ELT. Python mengambil data dan menyimpannya mentah apa adanya di S3. Snowflake memuatnya lewat COPY INTO dari external stage. dbt mengubahnya jadi mart dan menjalankan 57 tes kualitas data. Semuanya dijadwalkan dengan GitHub Actions."
3. **Keputusan yang bisa dibela.**
   - Kenapa raw disimpan sebagai teks: supaya nilai aneh seperti `"NA"` tidak menggagalkan load, tapi tertangkap tes.
   - Kenapa window-nya overlap: sumber merevisi data lama, jadi de-dup dilakukan di staging dengan `row_number()`.
   - Kenapa ada tes rekonsiliasi: total per bahan bakar harus sama dengan total yang dilaporkan sumber.
4. **Bukti bahwa tesnya bekerja.** "Di CI ada *chaos test*: saya sengaja memasukkan data rusak, dan build *wajib* gagal. Contohnya WTI pernah negatif −$36,98 pada April 2020, jadi batas harga saya taruh di seed per benchmark, bukan di-hardcode."
5. **Biaya dan trade-off.** "Ada resource monitor 20 kredit, warehouse XS auto-suspend 60 detik, dan fallback DuckDB setelah trial Snowflake habis."

Pertanyaan yang kemungkinan muncul, dan jawaban singkatnya:
- *Kenapa tidak pakai Airflow?* Satu DAG harian yang linear tidak butuh scheduler terpisah. GitHub Actions sudah cukup dan gratis. Kalau sudah ada banyak dependensi, sensor, atau backfill per partisi, baru pindah ke Airflow/Dagster.
- *Bagaimana kalau datanya jutaan baris?* Ubah mart menjadi model incremental dbt, partisi file per tanggal (sudah), dan gunakan clustering key di Snowflake.
- *Idempotensi?* S3 bersifat append-only, Snowflake mencatat file yang sudah dimuat (64 hari), dan DuckDB punya `_load_log`. Menjalankan ulang tidak membuat duplikat.

## Contoh bullet CV (sesuaikan dengan angka asli milikmu)

- Built an ELT pipeline for ASEAN power-sector and oil & gas price data (Ember, U.S. EIA): Python ingestion with retries, pagination and schema contracts → immutable NDJSON in AWS S3 → Snowflake `COPY INTO` via storage integration → dbt models, scheduled daily with GitHub Actions.
- Designed 57 dbt data-quality tests (grain uniqueness, range, freshness, cross-source reconciliation) plus a CI "chaos test" proving corrupted data is blocked before reaching marts.
- Made the warehouse layer portable (Snowflake ↔ DuckDB) from one raw-table contract, keeping the pipeline running at zero cost after cloud trials ended.
