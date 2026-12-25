# ResurgeBoot

**[English version](README.en.md)**

ResurgeBoot crea **desde Windows** un pendrive para instalar versiones de macOS que Apple ya no permite en Macs antiguos (de Big Sur a Tahoe). Usa [OpenCore Legacy Patcher](https://github.com/dortania/OpenCore-Legacy-Patcher) (OCLP), de Dortania. Funciona como Rufus: sin cuentas, sin instalación, sin configurar nada.

> **ResurgeBoot no es un proyecto oficial ni está afiliado a Dortania ni a Acidanthera, ni cuenta con su respaldo.**
> Si tienes problemas con ResurgeBoot, no los reportes a Dortania: repórtalos en este proyecto.
>
> This product includes software developed by Dortania and OpenCore Legacy Patcher contributors.

> ⚠️ **Estado: en pruebas.** Todavía no se ha probado en un Mac real (ver [Qué está comprobado y qué no](#qué-está-comprobado-y-qué-no)). Por eso el **modo simulación** viene activado por defecto.

## Qué hace

1. Descarga de los servidores de Apple la **recuperación de macOS** (con `macrecovery`, de OpenCorePkg) y la verifica con la firma de Apple.
2. Construye el **EFI de OpenCore** de OCLP para el modelo de Mac que elijas y lo valida con `ocvalidate` (la herramienta oficial de OpenCore).
3. Descarga el **instalador de OCLP** (`OpenCore-Patcher.pkg`) desde GitHub y comprueba su SHA-256.
4. Borra el pendrive y lo prepara con dos particiones FAT32 (tabla GPT):
   - **OPENCORE** (2,5 GB, tipo EFI): OpenCore y la recuperación. Es la que el Mac muestra como «EFI Boot»; macOS la oculta.
   - **RESURGE** (el resto): `OpenCore-Patcher.pkg` y `LEEME-ResurgeBoot.txt` con los pasos a seguir en el Mac. macOS la muestra en el Finder.

El EFI y el `.pkg` son siempre de **la misma versión de OCLP**.

## Requisitos

- Windows 10 u 11 (64 bits). No hace falta instalar nada más.
- Un pendrive **USB extraíble**, de unos 4 GB o más. **Se borrará entero.**
- Conexión a internet en el PC (se descargan unos 1,5–2 GB).
- Para instalar en el Mac: muchas veces, **internet por cable (Ethernet)**. Ver más abajo.

## Cómo se usa

1. Descarga `ResurgeBoot-x.y.z.zip` y **descomprímelo entero**. No ejecutes nada desde dentro del ZIP.
2. Abre `ResurgeBoot.exe`. Pedirá permisos de administrador: hacen falta para borrar y formatear el pendrive.
   - El programa no está firmado digitalmente. Si Windows muestra «Windows protegió su PC», pulsa **Más información → Ejecutar de todas formas**.
3. Pulsa **Elegir dispositivo** y busca tu Mac por identificador (`iMac14,4`), nombre, año o tamaño.
   - En el Mac, el identificador está en: menú Apple → Acerca de este Mac → Más información → Informe del sistema → «Identificador del modelo».
4. Elige la **versión de macOS**. La marcada como *recomendada* es la más nueva con una versión estable de OCLP.
5. Elige el **pendrive**. Solo aparecen unidades USB extraíbles: el disco del sistema y los discos fijos nunca se muestran.
6. Desmarca **Modo simulación** solo cuando quieras escribir de verdad.
7. Pulsa **EMPEZAR**. ResurgeBoot muestra el nombre y el tamaño del pendrive y pide confirmación antes de borrarlo.
8. Puedes pulsar **CORRER EN SEGUNDO PLANO**. El progreso se ve en el botón de la barra de tareas, y al terminar aparece una notificación.

### Modo simulación

Con el modo simulación activado, ResurgeBoot hace todo lo que no toca el pendrive: consulta a Apple y a GitHub, y construye y valida el EFI en una carpeta temporal. Del resto solo muestra lo que haría (las órdenes exactas de PowerShell y `diskpart` y los archivos que copiaría). **No escribe nada en ningún disco.**

## En el Mac

Los pasos también están en `LEEME-ResurgeBoot.txt`, dentro del pendrive.

1. Si puedes, conecta el Mac a internet **por cable**.
2. Enciende el Mac manteniendo pulsada la tecla **Option (Alt)** y elige **EFI Boot**.
3. En el menú de OpenCore, elige la recuperación de macOS.
4. Si quieres instalar desde cero, borra el disco interno con Utilidad de Discos (APFS / GUID). **Esto borra todo lo que hay en el Mac.**
5. Elige **Reinstalar macOS**. Cada vez que el Mac se reinicie, vuelve a mantener Option y elige **EFI Boot**.
6. Ya en macOS, instala `OpenCore-Patcher.pkg` desde el pendrive y abre la app **OpenCore-Patcher**:
   - **Build and Install OpenCore** → en el disco interno, para no depender del pendrive.
   - **Post-Install Root Patch** → **Start Root Patching**, y reinicia.

### Root patches: hay que aplicarlos a mano la primera vez

Esto lo comprobamos leyendo el código de OCLP 2.5.1 y 3.0.0-rc.5; no se ha probado en un Mac:

- `OpenCore-Patcher.pkg` instala solo la app y su herramienta auxiliar (`ci_tooling/build_modules/package.py`). **No instala el aviso automático.**
- El servicio que avisa cuando faltan root patches (`com.dortania.opencore-legacy-patcher.auto-patch`) se instala **después del primer parcheo manual** (`sys_patch/sys_patch.py`, `InstallAutomaticPatchingServices`).
- OCLP también tiene `AutoPkg-Assets.pkg`, pero ese paquete parchea y **reinicia el Mac nada más instalarlo**, porque está pensado para ir dentro del instalador de macOS. ResurgeBoot no lo usa.

**Por tanto: la primera vez tienes que abrir OpenCore-Patcher y pulsar «Post-Install Root Patch».** Después, OCLP avisará solo cuando una actualización de macOS borre los parches.

### Internet por cable (Ethernet)

La recuperación descarga macOS desde Apple, así que necesita internet. En muchos Macs antiguos el Wi-Fi **no funciona hasta aplicar los root patches**. ResurgeBoot avisa al elegir el modelo y otra vez antes de empezar. La regla sale del código de OCLP (`sys_patch/patchsets/hardware/networking/`):

- Wi-Fi antiguo (Broadcom 4331/43224, Atheros): necesita root patch desde **Monterey**.
- Wi-Fi Broadcom 4360/NIC: necesita root patch desde **Sonoma**.
- Modelos sin Wi-Fi de serie: siempre por cable.
- Mac Pro (tarjetas cambiables) y chips sin regla en OCLP: marcados como «verificar».

Si tu Mac no tiene puerto Ethernet, necesitarás un adaptador USB o Thunderbolt a Ethernet. Ese dato (si el modelo tiene puerto o no) está deducido de las especificaciones de Apple y conviene revisarlo. Ver [docs/BASE-DE-DATOS.md](docs/BASE-DE-DATOS.md).

### macOS Tahoe (26)

Solo la versión **3.0.0-rc.5** de OCLP, que todavía es de prueba (*pre-release*), soporta Tahoe. ResurgeBoot la marca como **beta** y avisa antes de empezar. Para el resto de versiones usa OCLP **2.5.1** (estable).

## Seguridad

- Solo se listan **unidades extraíbles** (USB, SD o MMC con medio «Removable Media»). El disco del sistema, el de arranque y cualquier disco fijo quedan **siempre excluidos**.
- Antes de borrar, ResurgeBoot muestra **nombre y tamaño** del pendrive y pide confirmación explícita. El botón marcado por defecto es «No».
- Justo antes de formatear, el motor **vuelve a comprobar** que el disco sigue siendo el mismo (por su identificador único). Si cambió, se detiene.
- Todas las descargas se hacen **antes** de tocar el pendrive. Si algo falla o cancelas durante las descargas, el pendrive no se modifica.
- Si cancelas mientras se borra o se escribe, ResurgeBoot te avisa de que el pendrive quedará a medias. Mientras escribe, Windows tampoco se apaga sin preguntar.

## Qué está comprobado y qué no

ResurgeBoot ofrece todas las versiones de macOS que OpenCore Legacy Patcher admite para cada modelo, **sin ocultar ninguna**. Al lado de cada versión, la aplicación dice cuánto se ha comprobado en ese modelo:

- **probada**: instalación completa en un Mac real de ese modelo, y uso normal después.
- **probada en parte**: en un Mac real, la recuperación arranca y el instalador encuentra macOS, pero no se completó la instalación.
- **falló en pruebas**: se probó en un Mac real y no funcionó. La aplicación avisa antes de empezar.
- **sin probar**: nadie la ha probado todavía en ese modelo.
- **beta** (se suma a lo anterior): esa versión de OpenCore Legacy Patcher es todavía de prueba.

### Pruebas en Macs reales

Esta tabla sale de [engine/data/verificado.json](engine/data/verificado.json), el mismo archivo que usa la aplicación.

<!-- verificado:inicio -->
| Modelo | macOS | Método | Nivel | Resultado | Fecha |
|---|---|---|---|---|---|
| iMac14,4 | Ventura | Recuperación online | ✅ probada | Instalación completa desde la recuperación, OpenCore en el disco interno y root patches (Intel Haswell). Una semana de uso estable. | 2026-12-20 |
| iMac14,4 | Sequoia | Recuperación online | 🟡 probada en parte | La recuperación arranca y el instalador encuentra macOS. No se completó la instalación. | 2026-12 |

Cualquier combinación de modelo y versión que no esté en esta tabla está **sin probar**.
<!-- verificado:fin -->

Si pruebas ResurgeBoot en tu Mac, cuéntanos el modelo, la versión de macOS y qué pasó (aunque haya fallado).

### Comprobado en Windows

- Windows 11 y **Windows Sandbox** (un Windows limpio): la aplicación abre y funciona.
- Pendrive real (PHILIPS, 32 GB): se borra y se prepara con las dos particiones; el Mac lo arranca como «EFI Boot».
- macrecovery obtiene de Apple las imágenes de recuperación y se verifican con la firma de Apple.
- El EFI se construye y pasa `ocvalidate` para **todos** los modelos: 83 con OCLP 2.5.1 y 86 con 3.0.0-rc.5. También con el motor empaquetado, sin Python instalado.
- Pruebas automáticas del motor: reglas de discos (solo extraíbles), particiones, espera del volumen, textos en los dos idiomas y base de datos.

### Sin comprobar

- Todos los modelos salvo el iMac14,4, y las versiones Big Sur, Monterey, Sonoma y Tahoe en cualquier Mac.
- Macs que necesitan cable de red para la recuperación.
- Cancelar a mitad de borrar o copiar un pendrive real (solo probado en simulación).
- Otros discos conectados a la vez (disco externo USB, lector de tarjetas): solo con pruebas automáticas simuladas.

Detalle técnico en [docs/VERIFICACION-PASO1.md](docs/VERIFICACION-PASO1.md).

## Antivirus, SmartScreen y sumas de verificación

ResurgeBoot **todavía no está firmado digitalmente**. Por eso:

- **Windows SmartScreen** puede mostrar «Windows protegió su PC». Si descargaste ResurgeBoot de la página oficial de *releases* y la suma de verificación coincide (ver abajo), pulsa «Más información» → «Ejecutar de todas formas».
- **Algunos antivirus pueden marcarlo como sospechoso** aunque no lo sea (un *falso positivo*). Suele pasar porque:
  - el motor está empaquetado con PyInstaller, un método que también usan algunos programas maliciosos;
  - pide permisos de administrador;
  - usa PowerShell y diskpart para borrar el pendrive.

  Durante el desarrollo, Avast llegó a bloquear la copia del motor.

**Cómo comprobar que tu copia es la buena:**

1. Junto a cada *release* se publica `ResurgeBoot-x.y.z.zip.sha256`. En PowerShell, calcula la suma de tu ZIP y compárala:
   ```powershell
   Get-FileHash .\ResurgeBoot-0.1.0.zip -Algorithm SHA256
   ```
2. Dentro de la carpeta, `SHA256SUMS.txt` tiene las sumas de `ResurgeBoot.exe` y del motor. Puedes buscarlas en [VirusTotal](https://www.virustotal.com/) sin subir los archivos.
3. Si tu antivirus lo bloquea, **no lo desactives entero**. Comprueba la suma y, si coincide, añade una excepción solo para la carpeta de ResurgeBoot. También puedes avisar del falso positivo a tu antivirus.

El código es abierto: también puedes compilarlo tú mismo (siguiente sección).

## Compilar desde el código

Necesitas Windows 10/11 y [Python](https://www.python.org/) 3.12 o superior (probado con 3.14) en el PATH. Desde la carpeta del proyecto, en PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

El script:

1. Crea un entorno aislado en `build\venv` e instala PyInstaller (versiones fijas en `engine\requirements-build.txt`).
2. Descarga de GitHub el código de Dortania y Acidanthera (`engine\tools\fetch_vendor.py`), en versiones fijas.
3. Ejecuta las pruebas del motor, lo empaqueta con PyInstaller y comprueba el motor empaquetado.
4. Compila la interfaz con el compilador de C# que trae Windows (no hace falta Visual Studio).
5. Deja el resultado en `dist\ResurgeBoot\` y en `dist\ResurgeBoot-x.y.z.zip`, con sus sumas SHA-256 (`SHA256SUMS.txt` dentro de la carpeta y `ResurgeBoot-x.y.z.zip.sha256` al lado del ZIP).

El script no toca ningún disco.

### Estructura

| Carpeta | Contenido |
|---|---|
| `ui\` | Interfaz (C# WinForms, .NET Framework 4.8). Textos en `ui\resources\Strings.es.resx` / `Strings.en.resx`. |
| `engine\resurgeboot\` | Motor (Python): descarga, EFI, pendrive, base de datos de modelos, textos. |
| `engine\resurgeboot_engine.py` | Línea de comandos del motor. La interfaz habla con él por JSON Lines (ver `engine\resurgeboot\protocol.py`). |
| `engine\data\models.json` | Base de datos de modelos, generada por `engine\tools\build_models_db.py` a partir de los datos de OCLP. |
| `engine\vendor\` | Código de Dortania y Acidanthera (se descarga; no está en el repositorio). |
| `docs\` | Fuentes y decisiones técnicas. |

## Contribuir

- ¿Lo has probado en tu Mac? Cuéntanos el resultado, aunque haya fallado: es lo que más ayuda. Usa la plantilla «Resultado en un Mac» de los *issues*.
- Para cambiar el código, lee antes [CONTRIBUTING.md](CONTRIBUTING.md): ResurgeBoot borra discos y hay reglas de seguridad obligatorias.
- Pasos para publicar una versión: [docs/PUBLICAR.md](docs/PUBLICAR.md).

## Licencias y créditos

- El código propio de ResurgeBoot se distribuye con licencia **BSD 3-Clause** ([LICENSE.txt](LICENSE.txt)).
- **OpenCore Legacy Patcher**, de Dortania y sus colaboradores: se usan su código y sus *payloads* sin modificar. Tiene su propia licencia de tipo BSD. *This product includes software developed by Dortania and OpenCore Legacy Patcher contributors.*
- **macrecovery** y **ocvalidate**, de [OpenCorePkg](https://github.com/acidanthera/OpenCorePkg) (Acidanthera): licencia BSD 3-Clause.
- **Python**, **packaging** y **PyInstaller** van dentro del motor empaquetado.

Los textos completos de todas las licencias de terceros están en `THIRD-PARTY-NOTICES.txt`, dentro del ZIP.

«Mac», «macOS» e «iMac» son marcas de Apple Inc. ResurgeBoot no está relacionado con Apple.
