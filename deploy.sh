#!/usr/bin/env bash
# Pemakaian:
#   ./deploy.sh            -> pasang / update tema + panel Lab di Horizon
#   ./deploy.sh cleanup    -> hapus kustomisasi (rollback ke Horizon bawaan)
set -euo pipefail
cd "$(dirname "$0")"

# Pasang ansible + sshpass bila belum ada (Ubuntu)
if ! command -v ansible-playbook >/dev/null || ! command -v sshpass >/dev/null; then
  sudo apt-get update -qq
  sudo apt-get install -y ansible sshpass
fi

if [[ "${1:-}" == "cleanup" ]]; then
  ansible-playbook cleanup.yml
else
  ansible-playbook site.yml
fi
