# Informe: usar el instalador completo de macOS desde Windows

Fecha: 19-12-2026. Estado: **propuesta, pendiente de aprobación**. No se ha cambiado el motor.

## Por qué

La recuperación descarga macOS desde Internet al instalar. En la primera prueba real (iMac14,4, Ventura) esa descarga falló con «No product found / Code=303». Con el instalador completo en el pendrive, la instalación no dependería de la red.

## Datos comprobados

Tamaño del instalador completo (`InstallAssistant.pkg`), leído del catálogo público de Apple el 19-12-2026:

| macOS | Versión en el catálogo | Tamaño |
|---|---|---|
| Big Sur | 11.7.11 | 11,56 GiB |
| Monterey | 12.7.6 | 11,56 GiB |
| Ventura | 13.7.8 | 11,37 GiB |
| Sonoma | 14.8.9 | 12,72 GiB |
| Sequoia | 15.8.4 | 14,58 GiB |
| Tahoe | 26.7.4 | 17,13 GiB |

- El archivo pesa más de 4 GiB, que es el máximo por archivo de FAT32. No cabe entero en la partición actual del pendrive.
- Todos esos instaladores incluyen «VMM-x86_64» entre los modelos compatibles. Es el requisito que usa OCLP (`sucatalog/products.py`, filtro «Missing VMM Support»).
- Parches de sistema (root patches) del iMac14,4, según el código de OCLP 2.5.1:
  - Gráficos Haswell (`sys_patch/patchsets/hardware/graphics/intel_haswell.py`):
    - no necesitan Kernel Debug Kit;
    - desde Sequoia necesitan «MetallibSupportPkg» (`requires_metallib_support_pkg`), que OCLP descarga para la build exacta de macOS.
  - En Ventura no hace falta descargar nada aparte del propio `.pkg` de OCLP, que ya dejamos en el pendrive.

## Opciones

### A. Dividir el instalador en trozos dentro de FAT32 (recomendada)

- **Cómo:**
  1. ResurgeBoot descarga `InstallAssistant.pkg` y lo guarda en trozos de menos de 4 GiB en la misma partición FAT32.
  2. En la recuperación, una orden de Terminal los une sobre el disco interno ya borrado.
  3. Después:
     - `pkgutil --check-signature` comprueba la firma de Apple;
     - `installer -pkg … -target "/Volumes/Macintosh HD"` crea la app «Instalar macOS»;
     - el `startosinstall` de esa app instala sin descargar nada.
- **Ventajas:**
  - Nada nuevo en Windows: sigue siendo una sola partición FAT32, formateada como ahora.
  - Si un trozo se corrompe, la firma de Apple lo detecta.
- **Arranque:** OpenCore sigue arrancando la recuperación igual que ahora, y eso ya se ha comprobado en el iMac. El instalador completo se usa desde dentro de la recuperación.
- **Pendrive:**
  - Ventura necesita unos 13,5 GiB: recuperación (~0,9), `.pkg` de OCLP (~0,9) e instalador (11,4).
  - Sequoia necesita unos 16,5 GiB, así que hay que subir el límite de partición de 16 a 32 GiB. Windows formatea FAT32 hasta 32 GB.
  - **Pendrive mínimo recomendado: 32 GB.**
- **Riesgos y lo que falta verificar en el Mac:**
  - que la recuperación tenga `installer`, `pkgutil` y `cat`;
  - que `startosinstall` funcione desde la recuperación en un Mac no compatible;
  - que haya espacio en el disco interno para el instalador y para macOS.
  - La instalación deja de ser «pulsar un botón»: hay que escribir órdenes en la Terminal. Se puede reducir a una sola orden con un script en el pendrive.

### B. Segunda partición exFAT con el instalador entero

- **Cómo:** el pendrive lleva dos particiones: FAT32, para EFI y recuperación, y exFAT, con `InstallAssistant.pkg` entero. Windows formatea exFAT sin herramientas extra. Desde la recuperación se ejecutan `installer` y `startosinstall` igual que en la opción A.
- **Ventajas:** no hay que unir trozos.
- **Riesgos:**
  - Dos particiones en un medio extraíble: Windows lo permite desde Windows 10 1703, pero ya hemos visto que Windows limita operaciones en pendrives.
  - Que la recuperación monte exFAT está sin verificar.
  - Más código de particionado, que es la parte peligrosa.

### C. Volumen HFS+ escrito directamente (como hace OCLP en el Mac)

- **Cómo:** crear desde Windows un volumen HFS+ con la app del instalador, como el de `createinstallmedia`. Así OpenCore lo arrancaría directamente.
- **Problema:** Windows no sabe escribir HFS+. Habría que:
  - escribir el sistema de archivos HFS+ nosotros mismos (mucho código y riesgo de corromper datos);
  - o usar herramientas externas: TransMac es de pago y cerrado, y `mkfs.hfsplus` necesita Linux o WSL2 con `wsl --mount` de un disco físico.
- **Riesgos:** altos. Se pierde la idea de «sin instalar nada» y la escritura del disco depende de terceros.
- **No recomendada.**

### D. Herramientas externas de terceros (ej. TransMac)

Mismos problemas que la opción C, más licencias y redistribución. **No recomendada.**

## Lo que no puedo verificar sin una Mac

- Los puntos marcados en A y B: órdenes disponibles en la recuperación, `startosinstall` y montaje de exFAT.
- Que el resultado arranque y que los root patches se apliquen igual que con OCLP original.

## Propuesta

1. Hacer primero una **prueba a mano** de la opción A en el iMac, sin cambiar ResurgeBoot. Copiaría los trozos en el pendrive (necesita tu permiso para escribir en él) y te daría las órdenes exactas.
2. Si funciona, integrarlo en ResurgeBoot con un script en el pendrive y la casilla «Incluir instalador completo (necesita pendrive de 32 GB)».
