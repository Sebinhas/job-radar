# ☁️ Desplegar JobRadar en Oracle Cloud (gratis, 24/7)

El radar corre en una VM de **Oracle Cloud Always Free** dentro de Docker. Tu PC ya no tiene que estar encendido.

> Tiempo estimado: 20–30 min la primera vez.

## 1. Crear la cuenta
1. Regístrate en <https://www.oracle.com/cloud/free/>.
2. **Región de origen**: elige una cercana (ej. *Brazil East – São Paulo* o *US East – Ashburn*). **No se puede cambiar después**, y las VM gratis solo se crean en esa región.
3. Te piden tarjeta **solo para verificar**. Mientras uses recursos "Always Free" no te cobran.

## 2. Crear la VM
**Compute → Instances → Create instance**

| Campo | Valor |
|---|---|
| Image | **Canonical Ubuntu 24.04** |
| Shape | **Ampere → VM.Standard.A1.Flex**, 1 OCPU, 6 GB RAM (sobra). Si dice *"Out of capacity"*, reintenta más tarde o usa **VM.Standard.E2.1.Micro** (AMD, 1 GB: también funciona). |
| Networking | Deja la VCN por defecto, con IP pública asignada |
| SSH keys | **Generate a key pair for me → Save private key** (guárdala, ej. `C:\Users\<tú>\.ssh\oracle-radar.key`) |

Crea la instancia y copia su **Public IP address**.

> El radar no recibe conexiones de afuera (solo sale a internet), así que no hay que abrir puertos.

## 3. Preparar la VM
Desde PowerShell en tu PC:

```powershell
ssh -i C:\Users\<tú>\.ssh\oracle-radar.key ubuntu@<IP>
```

Si se queja de los permisos de la llave: `icacls C:\Users\<tú>\.ssh\oracle-radar.key /inheritance:r /grant:r "$($env:USERNAME):R"`

Ya dentro de la VM:

```bash
curl -fsSL https://raw.githubusercontent.com/Sebinhas/job-radar/main/deploy/setup-vm.sh | bash
exit
```

Instala Docker, pone la hora de Colombia, clona el repo en `~/job-radar` y crea `data/`.

## 4. Pasar tus secretos y arrancar
1. **Apaga el radar del PC** (`scripts\windows\detener_radar.bat`) para que la `radar.db` que vas a subir quede al día.
2. En la carpeta del proyecto:

```powershell
powershell -ExecutionPolicy Bypass -File deploy\subir.ps1 -Servidor ubuntu@<IP> -Llave C:\Users\<tú>\.ssh\oracle-radar.key
```

Sube `.env` y `perfil.yaml`, copia tu `radar.db` (para que no te avise otra vez de lo que ya viste), construye la imagen y arranca. Te debe llegar **🟢 Radar encendido** a Telegram.

3. **Quita el inicio automático del PC**: borra el acceso directo a `radar_oculto.vbs` en `shell:startup` (Win+R → `shell:startup`). Si quedan los dos corriendo, te llegan avisos duplicados.

## 5. Operación diaria (dentro de la VM)

```bash
cd ~/job-radar
docker compose logs -f --tail 50      # log en vivo
docker compose ps                     # estado (healthy = está latiendo)
docker compose restart                # tras editar config.yaml
docker compose down                   # detener (avisa por Telegram)
git pull && docker compose up -d --build   # actualizar a la última versión del repo
```

Desde tu PC, para actualizar el código y los secretos **sin pisar la DB del servidor**:

```powershell
powershell -ExecutionPolicy Bypass -File deploy\subir.ps1 -Servidor ubuntu@<IP> -Llave <llave> -SinDB
```

Los datos viven en `~/job-radar/data/` (`radar.db`, `radar.log`, `latido.txt`). Para sacar una copia: `scp -i <llave> ubuntu@<IP>:job-radar/data/radar.db .`

## ⚠️ Cosas a saber
- **Bloqueos por IP de datacenter**: si Computrabajo o Magneto bloquean la IP de Oracle, después de 3 rondas fallidas te llega *"lleva 3 rondas sin poder consultar"*. Revisa `docker compose logs`.
- **VM inactiva**: Oracle puede reclamar VM *Always Free* con uso de CPU muy bajo durante 7 días. Si te pasa, pásate a *Pay As You Go* (sigues sin pagar si te mantienes en los límites gratis) o vuelve a crearla con este mismo instructivo.
- Docker reinicia el radar solo si se cae o si se reinicia la VM (`restart: unless-stopped`).
