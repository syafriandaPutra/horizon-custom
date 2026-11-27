# horizon-custom

Horizon (dashboard OpenStack) versi sendiri untuk lab: **tema + branding** dan dashboard baru **Lab > Ringkasan Lab**. Dipasang ulang dengan satu perintah ke Horizon hasil deploy OpenStack berikutnya (kolla-ansible, openstack-ansible, atau Horizon paket biasa).

| Login | Lab > Ringkasan Lab (data contoh) |
|---|---|
| ![login](docs/login.png) | ![ringkasan](docs/ringkasan-lab.png) |

## Isi

- **Tema `labtheme`**: warna navbar/tombol, logo navbar dan logo login dibuat dari teks `brand_name` (tanpa file gambar). Jadi tema default untuk browser baru; tema Default/Material tetap bisa dipilih di menu user.
- **Dashboard "Lab" > "Ringkasan Lab"** (satu halaman):
  - kartu jumlah instance, volume, network, image di proyek aktif
  - pemakaian kuota (bar hijau/kuning/merah)
  - daftar instance + IP (+ host bila admin)
  - **admin saja**: status semua service nova/cinder, agent neutron, dan hypervisor; yang down diberi warna merah
  - endpoint publik dari service catalog
  - bila satu layanan error, halaman tetap tampil dengan pesan peringatan

## Pakai (setiap lab baru, setelah OpenStack selesai dideploy)

Dijalankan di **node deploy / controller1**, sebagai user `student`:

```bash
# 1. Ambil repo
git clone https://github.com/<user-github>/horizon-custom.git
cd horizon-custom

# 2. Isi IP semua node yang menjalankan Horizon (satu-satunya file yang diubah)
nano inventory.ini

# 3. Deploy (otomatis pasang ansible + sshpass bila belum ada)
bash deploy.sh
```

Ganti nama/warna: edit `group_vars/all.yml` (`brand_name`, `brand_primary`, dst.), lalu `bash deploy.sh` lagi.

## Cara kerja

`site.yml` (per node, `serial: 1` supaya Horizon HA tetap melayani) menyalin bundle ke `/opt/horizon-custom/build`, lalu `files/horizon-apply.sh`:

1. deteksi runtime: container docker `horizon` = **kolla**, container LXC `*horizon*` = **openstack-ansible**, selain itu **host** (apache)
2. cari Python yang berisi `openstack_dashboard`
3. salin `labdash/`, tema, file `enabled/` dan `local_settings.d/_99999_labcustom.py`
4. validasi (`manage.py check` + memuat URL panel). **Gagal = file dihapus lagi, Horizon tidak di-restart**
5. `collectstatic` + `compress`, restart Horizon

## Verifikasi

```bash
# Di controller (kolla): file kustom ada di dalam container
sudo docker exec horizon sh -c 'ls $(python3 -c "import openstack_dashboard,os;print(os.path.dirname(openstack_dashboard.__file__))")/local/enabled | grep lab'
```

Buka `http://<VIP-Horizon>/` (pakai jendela incognito, karena pilihan tema lama tersimpan di cookie), login `admin`, lalu menu **Lab > Ringkasan Lab**.

## Rollback

```bash
# Dari folder repo: hapus semua file kustom, rebuild static, restart Horizon
bash deploy.sh cleanup
```

## Catatan

- `kolla-ansible reconfigure/upgrade` bisa membuat ulang container horizon sehingga kustomisasi hilang. Cukup jalankan `bash deploy.sh` lagi.
- Password lab `student` ada di `group_vars/all.yml`. Hanya untuk lab.
- Diuji di Horizon 27 (pip, mode host). Mode kolla/openstack-ansible belum diuji di lab sungguhan.

## Struktur

```
inventory.ini                 # [horizon] node yang menjalankan Horizon
group_vars/all.yml            # login lab, branding, runtime
site.yml / cleanup.yml        # deploy & rollback
deploy.sh                     # pembungkus satu klik
files/horizon-apply.sh        # dijalankan di tiap node
files/labdash/                # dashboard Lab (Python/Django)
files/enabled/                # registrasi dashboard + panel
files/theme/labtheme/         # _styles.scss
templates/                    # _variables.scss, logo SVG, settings (dari group_vars)
```
