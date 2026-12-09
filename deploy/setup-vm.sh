#!/usr/bin/env bash
# Prepara una VM Ubuntu (Oracle Cloud Free u otra) para correr JobRadar con Docker.
# Uso, dentro de la VM:
#   curl -fsSL https://raw.githubusercontent.com/Sebinhas/job-radar/main/deploy/setup-vm.sh | bash
set -euo pipefail

REPO="${REPO:-https://github.com/Sebinhas/job-radar.git}"
DIR="${DIR:-$HOME/job-radar}"

echo "==> Zona horaria America/Bogota"
sudo timedatectl set-timezone America/Bogota || true

echo "==> Docker"
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
fi
sudo usermod -aG docker "$USER"
sudo systemctl enable --now docker

# Las VM pequeñas (1 GB, p. ej. VM.Standard.E2.1.Micro) necesitan swap para construir la imagen
if [ "$(free -m | awk '/^Mem:/{print $2}')" -lt 2000 ] && [ ! -f /swapfile ]; then
  echo "==> Swap de 2 GB (poca RAM)"
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
  sudo mkswap /swapfile && sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "==> Código en $DIR"
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" pull --ff-only
else
  sudo apt-get install -y git >/dev/null
  git clone "$REPO" "$DIR"
fi
mkdir -p "$DIR/data"
sudo chown 1000:1000 "$DIR/data"  # el contenedor corre como uid 1000

cat <<EOF

✅ VM lista. Falta subir tus secretos (.env, perfil.yaml y tu radar.db).
   Desde tu PC con Windows, en la carpeta del proyecto:

     powershell -ExecutionPolicy Bypass -File deploy\\subir.ps1 -Servidor ubuntu@<IP> -Llave <ruta-a-tu-llave>

   (Cierra y vuelve a abrir la sesión SSH para usar docker sin sudo.)
EOF
