#!/usr/bin/env bash
# Pasang / hapus kustomisasi Horizon (tema labtheme + dashboard Lab) di SATU node.
# Dipanggil oleh site.yml / cleanup.yml, tapi bisa juga dijalankan manual:
#   sudo bash horizon-apply.sh apply  /opt/horizon-custom/build [auto|kolla|osa|host]
#   sudo bash horizon-apply.sh remove /opt/horizon-custom/build [auto|kolla|osa|host]
# Env opsional: HZ_PYTHON=/path/python (paksa interpreter Horizon), HZ_NO_RESTART=1
set -euo pipefail

ACTION=${1:?apply|remove}
BUILD=${2:?folder build}
RUNTIME=${3:-auto}
log() { echo "[horizon-custom] $*"; }

# ---------- 1. Deteksi di mana Horizon berjalan ----------
if [[ $RUNTIME == auto ]]; then
  if command -v docker >/dev/null && docker ps --format '{{.Names}}' | grep -qx horizon; then
    RUNTIME=kolla
  elif command -v lxc-ls >/dev/null && lxc-ls -1 2>/dev/null | grep -q horizon; then
    RUNTIME=osa
  else
    RUNTIME=host
  fi
fi
case $RUNTIME in
  kolla) CT=horizon
         hz()    { docker exec -u root "$CT" "$@"; }
         hz_in() { docker exec -i -u root "$CT" "$@"; }
         restart_horizon() { docker restart "$CT" >/dev/null; } ;;
  osa)   CT=$(lxc-ls -1 | grep horizon | head -1)
         hz()    { lxc-attach -n "$CT" -- "$@"; }
         hz_in() { lxc-attach -n "$CT" -- "$@"; }
         restart_horizon() { hz systemctl restart apache2; } ;;
  host)  CT=-
         hz()    { "$@"; }
         hz_in() { "$@"; }
         restart_horizon() { systemctl restart apache2 2>/dev/null || systemctl restart httpd; } ;;
  *) echo "runtime tidak dikenal: $RUNTIME" >&2; exit 2 ;;
esac
log "runtime=$RUNTIME container=$CT"

# ---------- 2. Cari interpreter Python yang punya openstack_dashboard ----------
PY=${HZ_PYTHON:-$(hz sh -c 'for p in /var/lib/kolla/venv/bin/python3 /openstack/venvs/horizon*/bin/python3 python3; do
  "$p" -c "import openstack_dashboard" 2>/dev/null && { command -v "$p" 2>/dev/null || echo "$p"; } && exit 0; done; exit 1')} \
  || { echo "openstack_dashboard tidak ditemukan" >&2; exit 3; }
OD=$(hz "$PY" -c 'import openstack_dashboard,os;print(os.path.dirname(openstack_dashboard.__file__))')
SP=$(dirname "$OD")
log "python=$PY openstack_dashboard=$OD"

DEST_PKG=$SP/labdash
DEST_THEME=$OD/themes/labtheme
DEST_ENABLED=$OD/local/enabled
DEST_SETTINGS=$OD/local/local_settings.d

manage() { hz env PYTHONWARNINGS=ignore DJANGO_SETTINGS_MODULE=openstack_dashboard.settings "$PY" -m django "$@"; }

push_dir() {  # push_dir <src lokal> <tujuan di horizon>
  tar -C "$1" -cf - . | hz_in sh -c "rm -rf '$2' && mkdir -p '$2' && tar -C '$2' --no-same-owner -xf -"
}
push_file() { # push_file <src lokal> <folder tujuan>
  tar -C "$(dirname "$1")" -cf - "$(basename "$1")" | hz_in sh -c "mkdir -p '$2' && tar -C '$2' --no-same-owner -xf -"
}

remove_files() {
  hz rm -rf "$DEST_PKG" "$DEST_THEME" \
     "$DEST_ENABLED/_99990_lab.py" "$DEST_ENABLED/_99991_lab_overview.py" \
     "$DEST_SETTINGS/_99999_labcustom.py"
  hz sh -c "find '$OD/local' -name '_9999*_lab*.pyc' -delete" || true
}

rebuild_static() {
  local sr owner
  sr=$(manage shell -c 'from django.conf import settings; print(settings.STATIC_ROOT)' 2>/dev/null | tail -1)
  owner=$(hz stat -c '%U:%G' "$sr" 2>/dev/null || echo root:root)
  log "collectstatic + compress ke $sr"
  if [[ $ACTION == remove ]]; then hz rm -rf "$sr/themes/labtheme"; fi
  manage collectstatic --noinput --clear -v0
  manage compress --force -v0
  hz chown -R "$owner" "$sr"
}

# ---------- 3. Eksekusi ----------
if [[ $ACTION == apply ]]; then
  push_dir  "$BUILD/labdash"           "$DEST_PKG"
  push_dir  "$BUILD/theme/labtheme"    "$DEST_THEME"
  push_file "$BUILD/enabled/_99990_lab.py"          "$DEST_ENABLED"
  push_file "$BUILD/enabled/_99991_lab_overview.py" "$DEST_ENABLED"
  push_file "$BUILD/settings/_99999_labcustom.py"   "$DEST_SETTINGS"

  # Validasi sebelum restart: bila gagal, otomatis dikembalikan ke kondisi semula
  # (reverse() memaksa Horizon memuat semua dashboard, termasuk labdash)
  if ! { manage check && manage shell -c \
      "from django.urls import reverse; print('URL panel:', reverse('horizon:lab:overview:index'))"; } \
      >/tmp/horizon-custom-check.log 2>&1; then
    grep -v -i 'deprecat\|version_info' /tmp/horizon-custom-check.log | tail -20 >&2
    log "validasi GAGAL -> kustomisasi dihapus lagi, Horizon tidak di-restart"
    remove_files
    exit 4
  fi
  rebuild_static
elif [[ $ACTION == remove ]]; then
  remove_files
  rebuild_static
else
  echo "aksi tidak dikenal: $ACTION" >&2; exit 2
fi

[[ ${HZ_NO_RESTART:-0} == 1 ]] || { log "restart Horizon"; restart_horizon; }
log "$ACTION selesai"
