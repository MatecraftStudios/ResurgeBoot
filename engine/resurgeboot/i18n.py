"""
i18n.py - Textos del motor en español e inglés.

La interfaz pasa "--idioma es" o "--idioma en" y todos los mensajes que ve
el usuario (pasos, avisos, errores) salen en ese idioma. Los registros de
herramientas de terceros (OCLP, diskpart) se dejan tal cual.

Uso:  t("clave", nombre=valor, ...)  ->  texto con los valores puestos.
"""

_IDIOMA = "es"


def set_language(idioma: str) -> None:
    global _IDIOMA
    _IDIOMA = "en" if idioma == "en" else "es"


def language() -> str:
    return _IDIOMA


def t(clave: str, **valores) -> str:
    textos = TEXTOS.get(clave)
    if textos is None:
        return clave
    texto = textos[1] if _IDIOMA == "en" else textos[0]
    return texto.format(**valores) if valores else texto


# clave: (español, inglés)
TEXTOS = {
    # ---- Pasos (barra de progreso)
    "p_comprobar": ("Comprobando...", "Checking..."),
    "p_consultar": ("Consultando a Apple y GitHub...", "Contacting Apple and GitHub..."),
    "p_consultado": ("Consulta terminada", "Query finished"),
    "p_efi": ("Construyendo EFI de OpenCore para {modelo}...", "Building OpenCore EFI for {modelo}..."),
    "p_efi_ok": ("EFI construido y validado", "EFI built and validated"),
    "p_recovery": ("Descargando {nombre} · {detalle}", "Downloading {nombre} · {detalle}"),
    "p_verificando": ("Verificando imagen", "Verifying image"),
    "p_pkg": ("Descargando OpenCore Legacy Patcher · {detalle}", "Downloading OpenCore Legacy Patcher · {detalle}"),
    "p_formatear": ("Borrando y formateando {nombre}...", "Erasing and formatting {nombre}..."),
    "p_formateado": ("Pendrive formateado", "USB drive formatted"),
    "p_copiar": ("Copiando al pendrive · {hecho} / {total} MB", "Copying to the USB drive · {hecho} / {total} MB"),
    "p_finalizar": ("Terminando...", "Finishing..."),
    "p_listo": ("Listo", "Done"),
    "p_sim_recovery": ("[SIMULACIÓN] Descarga de la recuperación", "[SIMULATION] Recovery download"),
    "p_sim_pkg": ("[SIMULACIÓN] Descarga de OpenCore Legacy Patcher", "[SIMULATION] OpenCore Legacy Patcher download"),
    "p_sim_formatear": ("[SIMULACIÓN] Formateo", "[SIMULATION] Formatting"),
    "p_sim_copiar": ("[SIMULACIÓN] Copia", "[SIMULATION] Copy"),
    "p_sim_finalizar": ("[SIMULACIÓN] Finalizar", "[SIMULATION] Finish"),
    "p_sim_fin": ("Simulación terminada: no se escribió nada en ningún disco",
                  "Simulation finished: nothing was written to any disk"),

    # ---- Avisos
    "a_beta": ("{nombre} en este Mac usa OpenCore Legacy Patcher {tag}, que todavía es una versión de prueba (beta) de Dortania.",
               "{nombre} on this Mac uses OpenCore Legacy Patcher {tag}, which is still a test (beta) version from Dortania."),
    "a_nativo": ("{modelo} ya es compatible de serie con {nombre}: no necesitas OpenCore para esta versión.",
                 "{modelo} natively supports {nombre}: OpenCore is not needed for this version."),
    "a_eth_si": ("NECESITARÁS INTERNET POR CABLE (Ethernet). ", "YOU WILL NEED WIRED INTERNET (Ethernet). "),
    "a_eth_verificar": ("QUIZÁ NECESITES INTERNET POR CABLE (Ethernet), no está confirmado. ",
                        "YOU MAY NEED WIRED INTERNET (Ethernet); this is not confirmed. "),
    "a_eth_texto": ("La instalación de {nombre} descarga macOS desde Apple y el Wi-Fi del {modelo} probablemente no funcione durante la instalación. {motivo}",
                    "Installing {nombre} downloads macOS from Apple, and the Wi-Fi of the {modelo} will probably not work during installation. {motivo}"),
    "a_eth_adaptador": (" Este Mac no tiene puerto Ethernet: hace falta un adaptador USB o Thunderbolt a Ethernet.",
                        " This Mac has no Ethernet port: a USB or Thunderbolt to Ethernet adapter is needed."),
    "a_sim_sin_disco": ("[SIMULACIÓN] No se eligió pendrive: se omiten los pasos de disco.",
                        "[SIMULATION] No USB drive selected: disk steps are skipped."),

    # ---- Registro
    "l_pendrive": ("Pendrive: disco {numero} - {nombre} - {gb:.1f} GB", "USB drive: disk {numero} - {nombre} - {gb:.1f} GB"),
    "l_recovery": ("Recuperación: {producto}, {mb:.0f} MB", "Recovery: {producto}, {mb:.0f} MB"),
    "l_pkg": ("OpenCore Legacy Patcher {version}: {mb:.0f} MB", "OpenCore Legacy Patcher {version}: {mb:.0f} MB"),
    "l_resumen_efi": ("Resumen del EFI: {json}", "EFI summary: {json}"),
    "l_excluido": ("Disco {numero} ({nombre}) excluido: {motivo}.", "Disk {numero} ({nombre}) excluded: {motivo}."),
    "l_imagen": ("Imagen de recuperación de Apple: {producto} ({nombre})", "Apple recovery image: {producto} ({nombre})"),
    "l_imagen_ok": ("Imagen verificada con el chunklist de Apple.", "Image verified with Apple's chunklist."),
    "l_pkg_ok": ("{nombre} {tag} descargado y verificado (SHA-256).", "{nombre} {tag} downloaded and verified (SHA-256)."),
    "l_ocvalidate_ok": ("ocvalidate: config.plist válido (solo el aviso intencionado de OpenCore Legacy Patcher sobre BlessOverride).",
                        "ocvalidate: config.plist is valid (only OpenCore Legacy Patcher's intentional BlessOverride notice)."),
    "l_efi_ok": ("EFI construido. Contenido para la raíz del pendrive: {ruta}", "EFI built. Contents for the USB drive root: {ruta}"),
    "l_ignorado": ("[ResurgeBoot] Ignorado (solo afecta al Mac anfitrión): {orden}", "[ResurgeBoot] Ignored (only affects the host Mac): {orden}"),
    "l_sim_dmg": ("[SIMULACIÓN] Descargaría {url} ({mb:.0f} MB) y su chunklist, y los verificaría con macrecovery.",
                  "[SIMULATION] Would download {url} ({mb:.0f} MB) and its chunklist, and verify them with macrecovery."),
    "l_sim_pkg": ("[SIMULACIÓN] Descargaría {url} ({mb:.0f} MB) y comprobaría su SHA-256 {sha}.",
                  "[SIMULATION] Would download {url} ({mb:.0f} MB) and check its SHA-256 {sha}."),
    "l_sim_borrar": ("[SIMULACIÓN] Se BORRARÍA el disco {numero} ({nombre}, {gb:.1f} GB) con estas órdenes:",
                     "[SIMULATION] Disk {numero} ({nombre}, {gb:.1f} GB) would be ERASED with these commands:"),
    "l_sim_particiones": ("[SIMULACIÓN] Particiones: 1) {efi_label}, {efi:.1f} GB (OpenCore y recuperación; al final, tipo EFI) "
                          "y 2) {datos_label}, {datos:.1f} GB (OpenCore-Patcher.pkg e instrucciones; visible en macOS).",
                          "[SIMULATION] Partitions: 1) {efi_label}, {efi:.1f} GB (OpenCore and recovery; EFI type at the end) "
                          "and 2) {datos_label}, {datos:.1f} GB (OpenCore-Patcher.pkg and instructions; visible in macOS)."),
    "e_recovery_grande": ("La recuperación necesita {mb:.0f} MB y no cabe en la partición de OpenCore.",
                          "The recovery needs {mb:.0f} MB and does not fit in the OpenCore partition."),
    "l_sim_ps": ("[SIMULACIÓN] 1) PowerShell: comprobar, borrar, GPT y crear las dos particiones (sin letra):",
                 "[SIMULATION] 1) PowerShell: check, erase, GPT and create both partitions (no letter):"),
    "l_sim_fmt": ("[SIMULACIÓN] 3) Formatear FAT32 con PowerShell (si falla, con diskpart) y poner letras (P = OpenCore, Q = datos):",
                  "[SIMULATION] 3) Format FAT32 with PowerShell (diskpart if it fails) and assign letters (P = OpenCore, Q = data):"),
    "l_sim_esp": ("[SIMULACIÓN] Al final, intentar marcarla como EFI (en pendrives Windows puede negarse):",
                  "[SIMULATION] Finally, try to mark it as EFI (Windows may refuse on USB drives):"),
    "l_sim_espera": ("[SIMULACIÓN] 2) Esperar al volumen: rescan (Update-HostStorageCache) cada 1 s, hasta {segundos} s.",
                     "[SIMULATION] 2) Wait for the volume: rescan (Update-HostStorageCache) every 1 s, up to {segundos} s."),
    "l_format_volume_fallo": ("Format-Volume no pudo formatear; se prueba con diskpart. {detalle}",
                              "Format-Volume could not format; trying diskpart. {detalle}"),
    "l_diskpart_codigo": ("diskpart terminó con el código {codigo} (0x{hex}).", "diskpart ended with code {codigo} (0x{hex})."),
    "l_letra_ps_fallo": ("PowerShell no pudo poner la letra; se prueba con diskpart. {detalle}",
                         "PowerShell could not assign the letter; trying diskpart. {detalle}"),
    "l_esp_ok": ("Partición marcada como EFI (igual que el pendrive de OpenCore Legacy Patcher).", "Partition marked as EFI (same as the OpenCore Legacy Patcher USB drive)."),
    "a_esp_no": ("Windows no permitió marcar la partición como EFI en este pendrive (0x{hex}). Queda como partición FAT32 normal; "
                 "el Mac debería arrancarla igual, pero si no aparece «EFI Boot» al pulsar Option (⌥), avísanos.",
                 "Windows did not allow marking the partition as EFI on this USB drive (0x{hex}). It stays as a normal FAT32 partition; "
                 "the Mac should still boot it, but if «EFI Boot» does not appear when holding Option (⌥), let us know."),
    "e_formato": ("No se pudo formatear el pendrive en FAT32 tras {intentos} intentos (ni con PowerShell ni con diskpart). Mira los detalles.",
                  "Could not format the USB drive as FAT32 after {intentos} attempts (neither PowerShell nor diskpart). See the details."),
    "l_particion_creada": ("Partición creada: número {particion}.", "Partition created: number {particion}."),
    "l_volumen_listo": ("Windows creó el volumen tras {segundos} s de espera.", "Windows created the volume after waiting {segundos} s."),
    "l_reintento_formato": ("El formateo falló; reintento {intento} de {total}...", "Formatting failed; retry {intento} of {total}..."),
    "l_sim_copiaria": ("[SIMULACIÓN] Copiaría X:\\{ruta}", "[SIMULATION] Would copy X:\\{ruta}"),
    "l_sim_copiaria_dmg": ("[SIMULACIÓN] Copiaría X:\\com.apple.recovery.boot\\BaseSystem.dmg y BaseSystem.chunklist",
                           "[SIMULATION] Would copy X:\\com.apple.recovery.boot\\BaseSystem.dmg and BaseSystem.chunklist"),
    "l_sim_copiaria_pkg": ("[SIMULACIÓN] Copiaría Y:\\OpenCore-Patcher.pkg y Y:\\LEEME-ResurgeBoot.txt (partición RESURGE, visible en macOS)",
                           "[SIMULATION] Would copy Y:\\OpenCore-Patcher.pkg and Y:\\LEEME-ResurgeBoot.txt (RESURGE partition, visible in macOS)"),
    "l_sim_espacio": ("[SIMULACIÓN] Espacio necesario: {gb:.2f} GB", "[SIMULATION] Space needed: {gb:.2f} GB"),

    # ---- Final
    "f_simulacion": ("Simulación completada. No se escribió nada en ningún disco.",
                     "Simulation finished. Nothing was written to any disk."),
    "f_real": ("Pendrive creado correctamente.", "USB drive created successfully."),
    "f_cancelado": ("Cancelado", "Cancelled"),
    "f_modelos": ("{n} modelos", "{n} models"),
    "f_resultados": ("{n} resultados", "{n} results"),
    "f_efi": ("EFI para {modelo} construido en {ruta}", "EFI for {modelo} built in {ruta}"),

    # ---- Motivos para excluir un disco
    "d_sistema": ("es el disco del sistema", "it is the system disk"),
    "d_offline": ("está sin conexión", "it is offline"),
    "d_solo_lectura": ("es de solo lectura", "it is read-only"),
    "d_sin_medio": ("no tiene medio insertado", "no media inserted"),
    "d_virtual": ("es un disco virtual", "it is a virtual disk"),
    "d_bus": ("bus {bus} (no es USB/SD)", "bus {bus} (not USB/SD)"),
    "d_fijo": ("es un disco fijo (no extraíble)", "it is a fixed (non-removable) disk"),

    # ---- Errores (el código lo traduce también la interfaz; esto es el detalle)
    "e_modelo_desconocido": ("No hay ningún modelo con identificador '{id}'.", "There is no model with identifier '{id}'."),
    "e_version_no_soportada": ("{nombre} no está soportado por OpenCore Legacy Patcher en {modelo}.",
                               "{nombre} is not supported by OpenCore Legacy Patcher on {modelo}."),
    "e_modelo_no_soportado": ("OpenCore Legacy Patcher {tag} no soporta {modelo}.", "OpenCore Legacy Patcher {tag} does not support {modelo}."),
    "e_falta_disco": ("No se indicó el pendrive.", "No USB drive was specified."),
    "e_sin_admin": ("ResurgeBoot necesita ejecutarse como administrador.", "ResurgeBoot needs to run as administrator."),
    "e_pendrive_pequeno": ("El pendrive es demasiado pequeño: hacen falta {necesario:.1f} GB y la partición tendría {tiene:.1f} GB.",
                           "The USB drive is too small: {necesario:.1f} GB are needed and the partition would be {tiene:.1f} GB."),
    "e_powershell": ("PowerShell falló: {detalle}", "PowerShell failed: {detalle}"),
    "e_disco_no_permitido": ("El disco {numero} no se puede usar: {motivo}.", "Disk {numero} cannot be used: {motivo}."),
    "e_disco_cambiado": ("El disco seleccionado no coincide con el que confirmaste. ¿Se desconectó o cambió el pendrive? Vuelve a elegirlo.",
                         "The selected disk does not match the one you confirmed. Was the USB drive unplugged or changed? Select it again."),
    "e_disco_no_encontrado": ("No se encontró el disco {numero}.", "Disk {numero} was not found."),
    "e_sin_letras": ("No hay letras de unidad libres.", "There are no free drive letters."),
    "e_diskpart": ("diskpart terminó con error (código {codigo}). Mira el registro para ver el detalle.",
                   "diskpart failed (code {codigo}). See the log for details."),
    "e_sin_volumen_part": ("Windows no creó el volumen de la partición {particion} tras {segundos} s.",
                           "Windows did not create the volume for partition {particion} after {segundos} s."),
    "e_particion": ("No se pudo preparar el pendrive (borrar, GPT o crear la partición). {detalle}",
                    "Could not prepare the USB drive (erase, GPT or create the partition). {detalle}"),
    "e_sin_volumen": ("El volumen {letra}: no apareció tras formatear.", "Volume {letra}: did not appear after formatting."),
    "e_falta_macrecovery": ("No se encontró {ruta}. Ejecuta engine/tools/fetch_vendor.py.", "{ruta} was not found. Run engine/tools/fetch_vendor.py."),
    "e_red_apple": ("No se pudo contactar con los servidores de recuperación de Apple: {detalle}",
                    "Could not contact Apple's recovery servers: {detalle}"),
    "e_red_github": ("No se pudo consultar GitHub (release {tag} de OpenCore Legacy Patcher): {detalle}",
                     "Could not query GitHub (OpenCore Legacy Patcher release {tag}): {detalle}"),
    "e_descarga": ("Falló la descarga de {url}: {detalle}", "Download of {url} failed: {detalle}"),
    "e_descarga_incompleta": ("Se descargaron {hecho} bytes de {total}.", "Only {hecho} of {total} bytes were downloaded."),
    "e_imagen_firma": ("La imagen descargada no coincide con la firma de Apple.", "The downloaded image does not match Apple's signature."),
    "e_imagen_grande": ("La imagen descargada es más grande de lo esperado.", "The downloaded image is larger than expected."),
    "e_imagen_verificar": ("No se pudo verificar la imagen: {detalle}", "The image could not be verified: {detalle}"),
    "e_pkg_no_encontrado": ("La release {tag} de OpenCore Legacy Patcher no contiene {nombre}.", "OpenCore Legacy Patcher release {tag} does not contain {nombre}."),
    "e_pkg_corrupto": ("El SHA-256 del .pkg no coincide con el publicado en GitHub.", "The .pkg SHA-256 does not match the one published on GitHub."),
    "e_macos_only": ("El código de OpenCore Legacy Patcher intentó usar '{nombre}', que solo existe en macOS.",
                     "OpenCore Legacy Patcher code tried to use '{nombre}', which only exists on macOS."),
    "e_macos_programa": ("OpenCore Legacy Patcher intentó ejecutar un programa de macOS: {orden}", "OpenCore Legacy Patcher tried to run a macOS program: {orden}"),
    "e_falta_oclp": ("No se encontró el código de OpenCore Legacy Patcher en {ruta}. Ejecuta engine/tools/fetch_vendor.py.",
                     "OpenCore Legacy Patcher code was not found in {ruta}. Run engine/tools/fetch_vendor.py."),
    "e_oclp_doble": ("Ya hay otra versión de OpenCore Legacy Patcher cargada en este proceso.", "Another OpenCore Legacy Patcher version is already loaded in this process."),
    "e_sin_config": ("OpenCore Legacy Patcher terminó pero no se generó config.plist.", "OpenCore Legacy Patcher finished but no config.plist was generated."),
    "e_falta_ocvalidate": ("No se encontró {ruta}.", "{ruta} was not found."),
    "e_efi_invalido": ("ocvalidate encontró problemas en el config.plist:\n{lista}", "ocvalidate found problems in config.plist:\n{lista}"),
    "e_sin_cargador": ("No se encontró el cargador de OpenCore en el EFI generado.", "The OpenCore loader was not found in the generated EFI."),
    "e_falta_en_efi": ("Falta {ruta} en el EFI generado.", "{ruta} is missing from the generated EFI."),
    "e_comando": ("Falta el comando. Usa: versiones, modelos, buscar, modelo, unidades, efi o crear.",
                  "Missing command. Use: versiones, modelos, buscar, modelo, unidades, efi or crear."),
    "e_interno": ("Error interno inesperado: {detalle}", "Unexpected internal error: {detalle}"),
}
