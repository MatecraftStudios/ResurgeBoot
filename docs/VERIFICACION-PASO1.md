# ResurgeBoot – Paso 1: qué se verificó y qué no

Fecha: 2026-12-18. Fuentes fijadas en `engine/tools/fetch_vendor.py`:

- OpenCore Legacy Patcher **2.5.1** (estable) y **3.0.0-rc.5** (pre-release, la única versión con Tahoe): github.com/dortania/OpenCore-Legacy-Patcher
- macrecovery de OpenCorePkg, commit `f2b0aba`: github.com/acidanthera/OpenCorePkg/tree/master/Utilities/macrecovery
- ocvalidate.exe de OpenCorePkg 1.0.4 y 1.0.6 (las versiones de OpenCore que usa cada OCLP)

## Verificado en este PC con Windows

| Qué | Cómo |
|---|---|
| macrecovery funciona en Windows | Se consultó osrecovery.apple.com para Big Sur, Sequoia y Tahoe con los board-id de `recovery_urls.txt`. Apple devolvió imágenes válidas. |
| Descarga y verificación de la recuperación | Se descargó BaseSystem.dmg de Sequoia y se verificó con el chunklist firmado por Apple. |
| El constructor de EFI de OCLP funciona en Windows | Se construyó el EFI de **todos** los modelos soportados: 83 con OCLP 2.5.1 y 86 con 3.0.0-rc.5. Ninguno falló. |
| Los config.plist son válidos | Cada EFI pasó por `ocvalidate.exe` de la misma versión de OpenCore. Solo aparece el aviso `BlessOverride ... redundant`, que OCLP añade a propósito (`efi_builder/build.py`, "Work-around ocvalidate"). |
| Estructura del EFI | Es la misma que copia OCLP (`support/install.py`): `EFI/OC`, `System/Library/CoreServices/boot.efi` y `.VolumeIcon.icns`. En los iMac 4K/5K se usa además el truco de Product.efi + `/boot.efi`. |
| El .pkg de OCLP | El .pkg se encontró en la API de GitHub junto con su SHA-256 publicado. |
| Comportamiento de los root patches | Se leyó en el código de OCLP. Ver la sección siguiente. |
| Selección de discos | El disco del sistema queda excluido. Las reglas se probaron con discos simulados (16 pruebas). |

## Root patches: qué hace OCLP de verdad (leído en el código, no probado en un Mac)

- `OpenCore-Patcher.pkg` instala solo la app y su herramienta auxiliar (`ci_tooling/build_modules/package.py`). **No instala el servicio de aviso automático.**
- El servicio que avisa de los root patches que faltan (`com.dortania.opencore-legacy-patcher.auto-patch`) se instala:
  - después del **primer** parcheo hecho a mano (`sys_patch/sys_patch.py` → `InstallAutomaticPatchingServices`), o
  - con `AutoPkg-Assets.pkg`. Ese paquete parchea y **reinicia el Mac** en cuanto se instala, porque está pensado para ir dentro del instalador de macOS. No lo usamos.
- Conclusión: **la primera vez hay que abrir OpenCore-Patcher y pulsar "Post-Install Root Patch" a mano.** Después, OCLP avisa solo tras cada actualización de macOS.

## NO verificado (necesita un Mac real)

1. **Que el Mac arranque el pendrive.** Las particiones están en el formato de OCLP, pero creadas desde Windows: GPT, FAT32, tipo ESP. No se ha comprobado en un Mac que aparezca "EFI Boot".
2. **Que OpenCore muestre la recuperación desde `com.apple.recovery.boot`.** Es el método documentado por Dortania en su guía de OpenCore para PCs. Para que se vea sin pulsar Espacio, en el EFI del pendrive se cambió `HideAuxiliary` a `false`.
3. **Que "Reinstalar macOS" desde esa recuperación acepte un Mac no soportado.** Es lo más incierto. OCLP falsea la compatibilidad del modelo, pero normalmente instala con instaladores completos creados en macOS, no con la recuperación online. Hay que probarlo, sobre todo con Sonoma, Sequoia y Tahoe.
4. **Wi-Fi en la recuperación.** Las tarjetas que necesitan root patches no funcionan durante la instalación. Qué modelos necesitan Ethernet se estudiará en el paso 2.
5. **El EFI construido "para otro Mac"** sigue el mismo camino que la app oficial cuando eliges otro modelo, pero sin datos del hardware real. La app de OCLP recomienda reconstruirlo desde el propio Mac ("Build and Install OpenCore"), y así lo indican las instrucciones.
6. **Tahoe** depende de OCLP 3.0.0-rc.5, una versión de prueba.
7. **Formateo real.** Requiere permisos de administrador y se probará con `engine/tests/prueba_vhd.ps1` (disco virtual).

## Primera prueba real: iMac14,4 con Ventura (19-12-2026)

| Punto | Resultado |
|---|---|
| 1. Arranque del pendrive | **Funciona.** Aparece "EFI Boot" con el logo de OCLP. |
| 2. Recuperación desde `com.apple.recovery.boot` | **Funciona.** Carga la recuperación de Ventura. |
| 3. "Reinstalar macOS" en un Mac no soportado | **Falla.** "Consiguiendo información del instalador" termina en `OSISPredicateProduct: OS Installation Payload: No product found` y `Code=303`. Causa sin confirmar; ver abajo. |
| 4. Wi-Fi en la recuperación (Ventura, Broadcom 4360) | **Funciona.** Coincide con la base de datos: "necesita Ethernet: no" para Ventura en este modelo. |
| 7. Formateo real | **Funciona** en un pendrive real, tras los arreglos de espera del volumen y de "medios extraíbles". |

Lo que se ha comprobado sobre el fallo del punto 3 (sin un Mac):

- El EFI tiene los mismos ajustes que OCLP usa por defecto para el iMac14,4:
  - sin falsear el modelo (`serial_settings = "None"` en `support/defaults.py`);
  - `revpatch=sbvmm` con RestrictEvents;
  - el parche "Skip Board ID check".
- RestrictEvents fuerza `kern.hv_vmm_present = 1` siempre en recuperación e instaladores, con `sbvmm` activo (`RestrictEvents/SoftwareUpdate.cpp`, "Always return 1 in recovery/installers"). Así el Mac se presenta como "VMM-x86_64".
- El catálogo de Apple sí ofrece Ventura 13.7.8 (22H730) compatible con "VMM-x86_64", tanto en el catálogo de macOS 13 como en el de 15.
- **Comprobado en el iMac (recuperación de Ventura):**
  - `kern.hv_vmm_present: 1`;
  - Lilu y RestrictEvents están cargados;
  - `boot-args` contiene los valores de OCLP (`-lilubetaall`, `ipc_control_port_options=0`, `-nokcmismatchpanic`, `amfi=0x80`).

  El EFI funciona como se esperaba: el Mac se presenta como máquina virtual y aun así "Reinstalar macOS" no encuentra el producto. La recuperación en línea no sirve para este caso con los ajustes de OCLP. Opciones: instalador completo (ver INFORME-INSTALADOR-COMPLETO.md) o instalar antes Big Sur, que el modelo soporta de serie.

### Causa encontrada y arreglo (19-12-2026)

Los instaladores de Apple (archivo `.dist` de cada `InstallAssistant` del catálogo, script `installation-check`) aceptan el Mac si se cumple una de dos condiciones:

1. `machdep.cpu.features` contiene `VMM`: el procesador dice ser una máquina virtual.
2. El `board-id` del Mac está en su lista de modelos.

Pasa igual en Big Sur 11.7.11, Monterey 12.7.6, Ventura 13.7.8, Sonoma 14.8.9, Sequoia 15.8.4 y Tahoe 26.7.4: la comprobación `VMM` va antes que la lista.

`revpatch=sbvmm` solo cambia `kern.hv_vmm_present`, que esa comprobación no mira. Por eso el iMac14,4 era rechazado ("No product found").

**Arreglo:** el EFI del pendrive se construye con la opción de OCLP `set_vmm_cpuid = True`. `efi_builder/firmware.py` pone el bit `VMM` en `Kernel > Emulate > Cpuid1Data/Cpuid1Mask`. `tools/check_frozen.py` comprueba que todos los modelos lo llevan (169/169).

**Pendiente de probar en el iMac:**
- que "Reinstalar macOS" descargue ya Ventura;
- que `sysctl machdep.cpu.features` muestre `VMM` en la recuperación.

### Segunda prueba real (19/20-12-2026)

- Con la marca VMM, **"Reinstalar macOS" descargó e instaló Ventura** en el iMac14,4. Tardó unas 3 horas (descarga más instalación).
- Problemas encontrados y arreglos:
  - **El pendrive salía vacío en macOS.** macOS oculta las particiones de tipo EFI, y ahí estaba `OpenCore-Patcher.pkg`. Arreglo: el pendrive lleva ahora una segunda partición normal, "RESURGE", con el `.pkg` y las instrucciones. La partición de OpenCore no cambia: sigue siendo de tipo EFI, que es como arrancó.
  - **El Mac no arranca sin el pendrive.** Es lo esperado hasta instalar OpenCore en el disco interno: el `boot.efi` de Apple rechaza modelos no compatibles sin el parche de OpenCore. Las instrucciones del pendrive (`LEEME-ResurgeBoot.txt`) ahora lo explican.
- **Pendrive nuevo de dos particiones (20-12-2026), probado en el iMac14,4:** «EFI Boot» aparece, OpenCore muestra «Macintosh HD - Ventura» y arranca. La partición «RESURGE» se ve en el Finder. `OpenCore-Patcher.pkg` se instaló; «Build and Install OpenCore» en el disco interno funcionó, y también «Post-Install Root Patch». Tras reiniciar, Ventura arranca sin pendrive y funciona bien.
- Incidencia ajena a ResurgeBoot: esa mañana el disco duro interno no aparecía ni en la recuperación (solo se oían los ventiladores). Volvió a verse tras desenchufar el iMac. Posible señal de desgaste del disco.

> Nota (25-12-2026): el proyecto se llamaba **WinOCLP** y ahora se llama **ResurgeBoot**. La partición visible del pendrive se llamaba «WINOCLP» y ahora se llama «RESURGE». En las pruebas de arriba se usaban los nombres antiguos.

### Otras pruebas (diciembre de 2026, contadas por el usuario)

- **iMac14,4 con Sequoia:** la recuperación arranca y el instalador encuentra el producto. No se completó la instalación.
- **Windows Sandbox (Windows limpio):** la aplicación abre y funciona bien.

Las pruebas en Macs reales están en `engine/data/verificado.json`. La aplicación y los README usan ese archivo para mostrar el nivel de cada versión.
