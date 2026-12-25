"""
Pruebas del motor que NO tocan discos reales ni descargan archivos grandes.

Ejecutar desde la carpeta engine:
    python -m unittest discover -s tests -v
"""

import json
import subprocess
import sys
import tempfile
import os
import re
import unittest
from pathlib import Path
from unittest import mock

ENGINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ENGINE))

from resurgeboot import usb, versions  # noqa: E402


def disco(**cambios):
    """Disco falso con valores de un pendrive típico; 'cambios' los modifica."""
    d = {"Number": 3, "FriendlyName": "SanDisk Cruzer", "SerialNumber": "123", "UniqueId": "USB-ID-1",
         "Size": 16_000_000_000, "BusType": "USB", "IsSystem": False, "IsBoot": False,
         "IsOffline": False, "IsReadOnly": False, "PartitionStyle": "MBR",
         "MediaType": "Removable Media", "HoldsSystemDrive": False, "Volumes": []}
    d.update(cambios)
    return d


class ReglasDeDiscos(unittest.TestCase):
    """Las reglas que deciden qué disco se puede borrar."""

    def test_pendrive_normal_se_acepta(self):
        self.assertEqual(usb._rejection_reason(disco(), False), "")

    def test_particiones_sin_letra_no_dan_letras_raras(self):
        """Caso real: el PHILIPS ya preparado (dos particiones sin letra) salía con letras '\x00'."""
        vols = [{"Letter": "\x00"}, {"Letter": "\x00"}, {"Letter": ""}, {"Letter": None}, {"Letter": "D"}]
        self.assertEqual(usb._drive_letters(vols), ["D"])

    def test_disco_del_sistema_nunca(self):
        for campo in ["IsSystem", "IsBoot", "HoldsSystemDrive"]:
            self.assertIn("sistema", usb._rejection_reason(disco(**{campo: True}), True))

    def test_disco_fijo_usb_se_excluye(self):
        # Un SSD/HDD externo por USB aparece como "External hard disk media" o "Fixed".
        for mt in ["External hard disk media", "Fixed hard disk media", ""]:
            self.assertNotEqual(usb._rejection_reason(disco(MediaType=mt), False), "")

    def test_discos_internos_se_excluyen(self):
        for bus in ["NVMe", "SATA", "SAS", "RAID", "SCSI"]:
            self.assertNotEqual(usb._rejection_reason(disco(BusType=bus), False), "")

    def test_virtual_solo_con_permiso(self):
        vhd = disco(BusType="File Backed Virtual", MediaType="Fixed hard disk media")
        self.assertNotEqual(usb._rejection_reason(vhd, False), "")
        self.assertEqual(usb._rejection_reason(vhd, True), "")

    def test_sin_conexion_solo_lectura_o_vacio(self):
        self.assertNotEqual(usb._rejection_reason(disco(IsOffline=True), False), "")
        self.assertNotEqual(usb._rejection_reason(disco(IsReadOnly=True), False), "")
        self.assertNotEqual(usb._rejection_reason(disco(Size=0), False), "")

    def test_disco_cambiado_se_detecta(self):
        with mock.patch.object(usb, "_all_disks", return_value=[disco(UniqueId="OTRO")]):
            with self.assertRaises(usb.EngineError) as ctx:
                usb.find_and_check(3, "USB-ID-1", False)
            self.assertEqual(ctx.exception.codigo, "DISCO_CAMBIADO")

    def test_sin_confirmacion_no_se_acepta(self):
        with mock.patch.object(usb, "_all_disks", return_value=[disco()]):
            with self.assertRaises(usb.EngineError):
                usb.find_and_check(3, "", False)

    def test_disco_del_sistema_rechazado_aunque_se_confirme(self):
        with mock.patch.object(usb, "_all_disks", return_value=[disco(Number=0, IsSystem=True)]):
            with self.assertRaises(usb.EngineError) as ctx:
                usb.find_and_check(0, "USB-ID-1", True)
            self.assertEqual(ctx.exception.codigo, "DISCO_NO_PERMITIDO")


class Particion(unittest.TestCase):
    def test_dos_particiones_datos_maximo_31_gib(self):
        self.assertEqual(usb.layout_mb(128_000_000_000), (2560, 31 * 1024))

    def test_pendrive_pequeno_usa_todo(self):
        self.assertEqual(usb.layout_mb(8 * 2**30), (2560, 8 * 1024 - 16 - 2560))

    def test_pendrive_32gb_del_usuario(self):
        efi, datos = usb.layout_mb(31_457_280_000)   # PHILIPS USB, 31,5 GB
        self.assertEqual(efi, 2560)
        self.assertGreater(datos, 26_000)

    def test_scripts_apuntan_al_disco_y_particion_correctos(self):
        s = usb.diskpart_format_script(5, 2)
        self.assertTrue(s.startswith("rescan\nselect disk 5\nselect partition 2\n"))
        self.assertNotIn("assign", s)
        self.assertIn("-PartitionNumber 2", usb.ps_format_script(5, 2))
        self.assertIn("-NewFileSystemLabel 'RESURGE'", usb.ps_format_script(5, 3, usb.DATA_LABEL))
        self.assertIn('label="OPENCORE"', usb.diskpart_format_script(5, 2))
        self.assertIn("-FileSystem FAT32", usb.ps_format_script(5, 2))
        self.assertIn("set id=c12a7328-f81f-11d2-ba4b-00a0c93ec93b override", usb.diskpart_esp_script(5, 2))
        self.assertIn("format fs=fat32 quick", s)
        self.assertNotIn("clean", s)            # borrar es cosa del paso anterior
        f = usb.diskpart_finish_script(5, 2, "Z")
        self.assertIn("select partition 2", f)
        self.assertIn("remove letter=Z", f)
        self.assertNotIn("set id", f)

    def test_preparacion_comprueba_disco_y_crea_esp_sin_letra(self):
        ps = usb.ps_prepare_script(5, 2560, 20000, "USB-ID-'1")
        # Dos particiones: la primera de tamaño fijo, la segunda con el resto
        self.assertEqual(ps.count("New-Partition"), 2)
        self.assertIn("-Size ([int64]2560 * 1MB)", ps)
        self.assertIn("[int64]20000 * 1MB", ps)
        self.assertIn("RESURGEBOOT_DATOS=", ps)
        self.assertIn("Get-Disk -Number 5", ps)
        self.assertIn("'USB-ID-''1'", ps)        # comillas escapadas
        self.assertIn("RESURGEBOOT_DISCO_CAMBIADO", ps)
        # Partición de datos (Windows no deja formatear una EFI en un pendrive) y sin letra automática
        self.assertIn("-GptType '{ebd0a0a2-b9e5-4433-87c0-68b6b72699c7}'", ps)
        self.assertNotIn("c12a7328", ps)
        self.assertNotIn("-AssignDriveLetter", ps)
        self.assertEqual(ps.count("-NoDefaultDriveLetter $true"), 2)
        # Comprobar el disco ANTES de borrar nada
        self.assertLess(ps.index("RESURGEBOOT_DISCO_CAMBIADO"), ps.index("Clear-Disk"))
        # No suponer que Clear-Disk deja el disco en RAW (fallo real con un pendrive)
        self.assertIn("'RAW'   { Initialize-Disk -Number 5 -PartitionStyle GPT }", ps)
        self.assertIn("default { Set-Disk -Number 5 -PartitionStyle GPT }", ps)
        self.assertLess(ps.index("switch ([string]$d.PartitionStyle)"), ps.index("{ Initialize-Disk"))
        self.assertIn("Remove-Partition -Confirm:$false", ps)
        self.assertLess(ps.index("Remove-Partition"), ps.index("New-Partition"))
        # Las marcas deben salir sin error para que Python las lea
        self.assertNotIn("exit 3", ps)
        self.assertIn("'RESURGEBOOT_DISCO_CAMBIADO'; exit 0", ps)


class ScriptEsperaVolumen(unittest.TestCase):
    def test_detecta_volumen_de_particion_efi(self):
        """Get-Volume no muestra volúmenes de particiones EFI: hay que mirar AccessPaths."""
        ps = usb.ps_volume_ready_script(3, 2)
        self.assertIn("-PartitionNumber 2", ps)
        self.assertIn("AccessPaths", ps)
        self.assertIn("'\\\\?\\Volume*'", ps)
        self.assertIn("try { Update-HostStorageCache } catch { }", ps)   # rescan no bloqueante


class WindowsSimulado:
    """
    Imita a Windows al preparar un pendrive real:
    - el volumen de la partición nueva aparece unos segundos DESPUÉS de crearla;
      formatear antes falla con "No hay un volumen seleccionado" (2147942487).
      En los discos virtuales (VHD) aparece al instante: por eso no se veía.
    - en medios extraíbles Windows puede negar operaciones (0x8004255A, "No se
      admite la operación en medios extraíbles"), como pasó al formatear una
      partición de tipo EFI en el pendrive del usuario.
    """

    ERROR_SIN_VOLUMEN = 2147942487
    ERROR_EXTRAIBLE = 0x8004255A

    def __init__(self, volumen_tras=4, ps_formato_falla=0, diskpart_formato_falla=0,
                 disco_cambiado=False, esp_permitido=True):
        self.volumen_tras = volumen_tras
        self.ps_formato_falla = ps_formato_falla
        self.diskpart_formato_falla = diskpart_formato_falla
        self.disco_cambiado = disco_cambiado
        self.esp_permitido = esp_permitido
        self.consultas = 0
        self.rescans = 0
        self.eventos = []
        self.etiquetas = []
        self.letras = []

    @property
    def volumen_existe(self):
        return self.consultas >= self.volumen_tras

    def powershell(self, script):
        if "Clear-Disk" in script:
            self.eventos.append("preparar")
            return "RESURGEBOOT_DISCO_CAMBIADO\n" if self.disco_cambiado else "RESURGEBOOT_PARTICION=2\nRESURGEBOOT_DATOS=3\n"
        if "Update-HostStorageCache" in script:
            self.rescans += 1
            self.consultas += 1
            return "RESURGEBOOT_VOLUMEN=SI\n" if self.volumen_existe else "RESURGEBOOT_VOLUMEN=NO\n"
        if "Format-Volume" in script:
            if not self.volumen_existe:
                self.eventos.append("format-sin-volumen")
                raise usb.EngineError("POWERSHELL", "No volume")
            if self.ps_formato_falla > 0:
                self.ps_formato_falla -= 1
                self.eventos.append("ps-format-fallo")
                raise usb.EngineError("POWERSHELL", "Format-Volume : No se admite la operación en medios extraíbles.")
            self.eventos.append("formateado")
            self.etiquetas.append(re.search(r"-NewFileSystemLabel '([^']+)'", script).group(1))
            return "RESURGEBOOT_FORMATO=OK\n"
        if "Add-PartitionAccessPath" in script:
            self.eventos.append("letra")
            self.letras.append(re.search(r"-PartitionNumber (\d+) -AccessPath '(\w):", script).groups())
            return "RESURGEBOOT_LETRA=OK\n"
        raise AssertionError("script inesperado: " + script)

    def diskpart(self, script, check=True):
        if "format fs=fat32" in script:
            if not self.volumen_existe:
                self.eventos.append("format-sin-volumen")
                return self.ERROR_SIN_VOLUMEN, "No hay un volumen seleccionado."
            if self.diskpart_formato_falla > 0:
                self.diskpart_formato_falla -= 1
                self.eventos.append("dp-format-fallo")
                return self.ERROR_EXTRAIBLE, "No se admite la operación en medios extraíbles."
            self.eventos.append("formateado-diskpart")
            self.etiquetas.append(re.search(r'label="([^"]+)"', script).group(1))
            return 0, "DiskPart formateó el volumen correctamente."
        if "set id=" in script:
            self.eventos.append("esp" if self.esp_permitido else "esp-negado")
            return (0, "") if self.esp_permitido else (self.ERROR_EXTRAIBLE, "No se admite...")
        if "remove letter" in script:
            self.eventos.append("quitar-letra:" + re.search(r"select partition (\d+)", script).group(1))
        return 0, ""


class EsperaDelVolumen(unittest.TestCase):
    def ejecutar(self, win):
        esperas = []
        with mock.patch.object(usb, "is_admin", return_value=True), \
             mock.patch.object(usb, "_free_letters", return_value=["W", "V"]), \
             mock.patch.object(usb, "_filesystem", side_effect=lambda l: "FAT32" if "letra" in win.eventos else ""), \
             mock.patch.object(usb, "_powershell", side_effect=win.powershell), \
             mock.patch.object(usb, "_run_diskpart", side_effect=win.diskpart):
            resultado = usb.format_drive(3, 2560, 20000, "USB-ID-1", sleep=esperas.append)
        return resultado, esperas

    def test_espera_al_volumen_antes_de_formatear(self):
        win = WindowsSimulado(volumen_tras=4)
        partes, esperas = self.ejecutar(win)
        self.assertEqual(partes, {"efi": (2, "W"), "datos": (3, "V")})
        self.assertEqual(win.eventos, ["preparar", "formateado", "formateado", "letra", "letra"])
        self.assertEqual(win.etiquetas, ["OPENCORE", "RESURGE"])
        self.assertEqual(win.letras, [("2", "W"), ("3", "V")])
        self.assertEqual(esperas.count(1), 3)                                  # 3 esperas de 1 s

    def test_letras_solo_despues_de_formatear(self):
        win = WindowsSimulado(volumen_tras=1)
        self.ejecutar(win)
        self.assertLess(len(win.eventos) - 1 - win.eventos[::-1].index("formateado"), win.eventos.index("letra"))

    def test_sin_volumen_tras_15_segundos_no_formatea(self):
        win = WindowsSimulado(volumen_tras=999)
        with self.assertRaises(usb.EngineError) as ctx:
            self.ejecutar(win)
        self.assertEqual(ctx.exception.codigo, "SIN_VOLUMEN")
        self.assertEqual(win.rescans, usb.VOLUME_WAIT_S)
        self.assertNotIn("formateado", win.eventos)
        self.assertNotIn("format-sin-volumen", win.eventos)

    def test_pendrive_niega_format_volume_usa_diskpart(self):
        win = WindowsSimulado(volumen_tras=1, ps_formato_falla=9)
        self.ejecutar(win)
        self.assertEqual(win.eventos, ["preparar", "ps-format-fallo", "formateado-diskpart",
                                       "ps-format-fallo", "formateado-diskpart", "letra", "letra"])
        self.assertEqual(win.etiquetas, ["OPENCORE", "RESURGE"])

    def test_reintenta_si_todo_falla_una_vez(self):
        win = WindowsSimulado(volumen_tras=1, ps_formato_falla=1, diskpart_formato_falla=1)
        self.ejecutar(win)
        self.assertEqual(win.eventos, ["preparar", "ps-format-fallo", "dp-format-fallo", "formateado",
                                       "formateado", "letra", "letra"])

    def test_se_rinde_tras_3_intentos(self):
        win = WindowsSimulado(volumen_tras=1, ps_formato_falla=9, diskpart_formato_falla=9)
        with self.assertRaises(usb.EngineError) as ctx:
            self.ejecutar(win)
        self.assertEqual(ctx.exception.codigo, "FORMATO")
        self.assertEqual(win.eventos.count("dp-format-fallo"), usb.FORMAT_ATTEMPTS)
        self.assertNotIn("letra", win.eventos)

    def test_disco_cambiado_no_sigue(self):
        win = WindowsSimulado(disco_cambiado=True)
        with self.assertRaises(usb.EngineError) as ctx:
            self.ejecutar(win)
        self.assertEqual(ctx.exception.codigo, "DISCO_CAMBIADO")
        self.assertEqual(win.eventos, ["preparar"])
        self.assertEqual(win.rescans, 0)

    def test_marca_disco_cambiado_pasa_por_powershell_real(self):
        """La marca llega a Python a través de _powershell (código de salida 0)."""
        import subprocess as sp
        falso = sp.CompletedProcess(args=[], returncode=0, stdout="RESURGEBOOT_DISCO_CAMBIADO\n", stderr="")
        with mock.patch.object(usb, "is_admin", return_value=True), \
             mock.patch.object(usb.subprocess, "run", return_value=falso) as run:
            with self.assertRaises(usb.EngineError) as ctx:
                usb.format_drive(3, 2560, 20000, "USB-ID-1", sleep=lambda s: None)
        self.assertEqual(ctx.exception.codigo, "DISCO_CAMBIADO")
        self.assertEqual(run.call_count, 1)   # no se ejecutó nada más (ni diskpart)
        script = run.call_args[0][0][-1]
        self.assertTrue(script.startswith("[Console]::OutputEncoding = [System.Text.Encoding]::UTF8"))

    def test_comportamiento_antiguo_reproducia_el_fallo(self):
        """Sin esperar (como antes), el pendrive real fallaba: el simulador lo reproduce."""
        win = WindowsSimulado(volumen_tras=4)
        win.powershell(usb.ps_prepare_script(3, 2560, 20000, "USB-ID-1"))
        codigo, texto = win.diskpart(usb.diskpart_format_script(3, 2))
        self.assertEqual(codigo, WindowsSimulado.ERROR_SIN_VOLUMEN)


class Finalizar(unittest.TestCase):
    def finalizar(self, win):
        with mock.patch.object(usb, "_run_diskpart", side_effect=win.diskpart), \
             mock.patch.object(usb, "aviso") as aviso:
            usb.finish_drive(3, {"efi": (2, "W"), "datos": (3, "V")})
        return aviso

    def test_marca_efi_solo_la_primera(self):
        win = WindowsSimulado()
        aviso = self.finalizar(win)
        self.assertEqual(win.eventos, ["quitar-letra:3", "quitar-letra:2", "esp"])
        aviso.assert_not_called()

    def test_si_windows_niega_efi_avisa_sin_fallar(self):
        win = WindowsSimulado(esp_permitido=False)
        aviso = self.finalizar(win)          # no lanza error
        self.assertEqual(win.eventos, ["quitar-letra:3", "quitar-letra:2", "esp-negado"])
        aviso.assert_called_once()
        self.assertIn("8004255A", aviso.call_args[0][0])

    def test_esp_va_a_la_particion_de_opencore(self):
        s = usb.diskpart_esp_script(3, 2)
        self.assertIn("select partition 2", s)


class SalidaDiskpart(unittest.TestCase):
    def test_tildes_con_pagina_oem(self):
        # "Microsoft DiskPart versión" tal como lo escribe diskpart en un Windows en español (cp850)
        datos = "Microsoft DiskPart versión 10.0 - partición".encode("cp850")
        with mock.patch.object(usb, "_oem_encoding", return_value="cp850"):
            self.assertEqual(usb.decode_console(datos), "Microsoft DiskPart versión 10.0 - partición")

    def test_sistema_de_archivos_de_c(self):
        self.assertEqual(usb._filesystem(os.environ.get("SystemDrive", "C:")[0]), "NTFS")
        self.assertEqual(usb._filesystem("Q") if not Path("Q:\\").exists() else "", "")

    def test_pagina_oem_del_sistema(self):
        cp = usb._oem_encoding()
        self.assertTrue(cp.startswith("cp"))
        "ó".encode(cp)   # la página OEM de este Windows existe en Python


class Versiones(unittest.TestCase):
    def test_board_ids_coinciden_con_recovery_urls(self):
        """Los board-id de versions.py deben estar en recovery_urls.txt de OpenCorePkg."""
        texto = (ENGINE / "vendor" / "macrecovery" / "recovery_urls.txt").read_text(encoding="utf-8")
        for v in versions.VERSIONS:
            self.assertIn(v.board_id, texto, v.clave)

    def test_tahoe_es_beta(self):
        self.assertTrue(versions.get("tahoe").beta)
        self.assertFalse(versions.get("sequoia").beta)


class Protocolo(unittest.TestCase):
    def test_salida_es_json_lines(self):
        out = subprocess.run([sys.executable, str(ENGINE / "resurgeboot_engine.py"), "versiones"],
                             capture_output=True, text=True, encoding="utf-8")
        lineas = [json.loads(l) for l in out.stdout.splitlines()]
        self.assertEqual(lineas[-1]["tipo"], "fin")
        self.assertTrue(lineas[-1]["ok"])

    def test_error_claro_con_version_desconocida(self):
        out = subprocess.run([sys.executable, str(ENGINE / "resurgeboot_engine.py"), "crear",
                              "--modelo", "iMac14,4", "--macos", "catalina"],
                             capture_output=True, text=True, encoding="utf-8")
        tipos = [json.loads(l)["tipo"] for l in out.stdout.splitlines()]
        self.assertIn("error", tipos)
        self.assertEqual(out.returncode, 1)



class TestTextos(unittest.TestCase):
    """Todos los textos que usa el motor existen en español e inglés."""

    def test_claves_usadas_existen(self):
        import re
        from resurgeboot import i18n
        raiz = Path(__file__).resolve().parent.parent
        usadas = set()
        archivos = [f for f in (raiz / "resurgeboot").glob("*.py") if f.name != "i18n.py"]
        for f in archivos + [raiz / "resurgeboot_engine.py"]:
            usadas |= set(re.findall(r'\bt\("([a-z_]+)"', f.read_text(encoding="utf-8")))
        usadas |= {"a_eth_si", "a_eth_verificar"}   # se eligen con un "if"
        faltan = sorted(usadas - set(i18n.TEXTOS))
        self.assertEqual(faltan, [])
        for clave, (es, en) in i18n.TEXTOS.items():
            self.assertTrue(es and en, clave)

    def test_ingles(self):
        from resurgeboot import i18n
        try:
            i18n.set_language("en")
            self.assertEqual(i18n.t("p_comprobar"), "Checking...")
            self.assertIn("iMac99,1", i18n.t("e_modelo_desconocido", id="iMac99,1"))
        finally:
            i18n.set_language("es")
        self.assertEqual(i18n.t("p_comprobar"), "Comprobando...")

    def test_motivo_ethernet_en(self):
        from resurgeboot import models
        for m in models.load():
            for v in m["versiones"]:
                self.assertTrue(v["motivo_ethernet_en"], (m["id"], v["clave"]))

if __name__ == "__main__":
    unittest.main()


class BaseDeDatos(unittest.TestCase):
    """Base de datos de modelos (data/models.json) y búsqueda."""

    @classmethod
    def setUpClass(cls):
        from resurgeboot import models
        cls.M = models
        cls.db = models.load()

    def test_campos_obligatorios(self):
        for m in self.db:
            for campo in ["id", "nombre", "anios", "categoria", "ultima_macos", "recomendada",
                          "necesita_ethernet", "versiones"]:
                self.assertIn(campo, m, m["id"])
            self.assertIn(m["necesita_ethernet"], ("si", "no", "verificar"))
            self.assertIn(m["categoria"], ("macbook", "imac", "mini", "otros"))

    def test_coincide_con_oclp(self):
        """Exactamente los modelos de SupportedSMBIOS de las dos versiones de OCLP."""
        import re
        ids = set()
        for tag in ["2.5.1", "3.0.0-rc.5"]:
            txt = (ENGINE / "vendor" / f"oclp-{tag}" / "opencore_legacy_patcher" / "datasets" / "model_array.py").read_text(encoding="utf-8")
            bloque = txt.split("SupportedSMBIOS = [", 1)[1].split("]", 1)[0]
            ids |= {x for x in re.findall(r'^\s*"([^"]+)"', bloque, re.M) if x != "Dortania1,1"}
        self.assertEqual(ids, {m["id"] for m in self.db})

    def test_ejemplo_del_enunciado(self):
        m = self.M.get("iMac14,4")
        self.assertEqual(m["categoria"], "imac")
        self.assertEqual(m["nombre"]["es"], "iMac (21,5 pulgadas, mediados de 2014)")
        self.assertEqual(self.M.display(m), "iMac (21,5 pulgadas, mediados de 2014) · iMac14,4")

    def test_ethernet_segun_reglas_de_oclp(self):
        m = self.M.get("iMac14,4")   # Broadcom NIC moderno: necesita parche desde Sonoma
        eth = {v["clave"]: v["necesita_ethernet"] for v in m["versiones"]}
        self.assertEqual(eth["ventura"], "no")
        self.assertEqual(eth["sonoma"], "si")
        m = self.M.get("iMac12,1")   # Atheros: necesita parche desde Monterey
        eth = {v["clave"]: v["necesita_ethernet"] for v in m["versiones"]}
        self.assertEqual(eth["big_sur"], "no")
        self.assertEqual(eth["monterey"], "si")
        self.assertEqual(self.M.get("Xserve3,1")["necesita_ethernet"], "si")  # sin Wi-Fi

    def test_tahoe_beta_y_recomendada_estable(self):
        for m in self.db:
            for v in m["versiones"]:
                if v["clave"] == "tahoe":
                    self.assertTrue(v["beta"])
            rec = self.M.version_entry(m, m["recomendada"])
            if any(not v["beta"] for v in m["versiones"]):
                self.assertFalse(rec["beta"], m["id"])

    def test_casos_de_busqueda_compartidos(self):
        casos = json.loads((ENGINE / "tests" / "search_cases.json").read_text(encoding="utf-8"))["casos"]
        for c in casos:
            ids = [m["id"] for m in self.M.search(c["q"])]
            with self.subTest(q=c["q"]):
                if "primero" in c:
                    self.assertEqual(ids[0], c["primero"])
                if "total" in c:
                    self.assertEqual(len(ids), c["total"])
                for x in c.get("contiene", []):
                    self.assertIn(x, ids)
                for x in c.get("no_contiene", []):
                    self.assertNotIn(x, ids)

    def test_desplegables_cubren_todo(self):
        total = sum(len(self.M.by_category(c)) for c in self.M.CATEGORIAS)
        self.assertEqual(total, len(self.db))


class Verificacion(unittest.TestCase):
    """Niveles de verificación: engine/data/verificado.json, la interfaz y los README."""

    def setUp(self):
        from resurgeboot import models
        self.M = models
        self.pruebas = models.load_verified()

    def test_archivo_valido(self):
        self.assertTrue(self.pruebas)
        for p in self.pruebas:
            m = self.M.get(p["modelo"])
            self.assertIsNotNone(m, p["modelo"])
            self.assertIsNotNone(self.M.version_entry(m, p["macos"]), (p["modelo"], p["macos"]))
            self.assertIn(p["nivel"], ("probada", "parcial", "fallida"))
            self.assertTrue(p["resultado"]["es"] and p["resultado"]["en"])
            self.assertTrue(p["fecha"])

    def test_imac144(self):
        niveles = {v["clave"]: v["verificacion"] for v in self.M.get("iMac14,4")["versiones"]}
        self.assertEqual(niveles["ventura"], "probada")
        self.assertEqual(niveles["sequoia"], "parcial")
        self.assertEqual(niveles["tahoe"], "sin_probar")

    def test_ninguna_version_se_oculta(self):
        """Todas las versiones siguen ahí; las no probadas salen como 'sin_probar'."""
        for m in self.M.load():
            self.assertEqual(len(m["versiones"]), 6, m["id"])
            for v in m["versiones"]:
                self.assertIn(v["verificacion"], self.M.NIVELES)

    def test_gana_el_mejor_nivel(self):
        modelos = [{"id": "X", "versiones": [{"clave": "ventura"}]}]
        self.M.add_verification(modelos, [{"modelo": "X", "macos": "ventura", "nivel": "fallida"},
                                          {"modelo": "X", "macos": "ventura", "nivel": "probada"}])
        self.assertEqual(modelos[0]["versiones"][0]["verificacion"], "probada")

    def test_textos_de_la_interfaz(self):
        for idioma in ("es", "en"):
            resx = (ENGINE.parent / "ui" / "resources" / f"Strings.{idioma}.resx").read_text(encoding="utf-8-sig")
            for nivel in self.M.NIVELES:
                self.assertIn(f'name="Ver_{nivel}"', resx)
            for clave in ("Verif_probada", "Verif_parcial", "Verif_fallida", "Verif_Untested"):
                self.assertIn(f'name="{clave}"', resx)

    def test_readme_al_dia(self):
        """Si falla: python engine/tools/tabla_verificado.py"""
        sys.path.insert(0, str(ENGINE / "tools"))
        import tabla_verificado
        for nombre, lang in (("README.md", "es"), ("README.en.md", "en")):
            texto = (ENGINE.parent / nombre).read_text(encoding="utf-8")
            self.assertEqual(tabla_verificado.actualizar(texto, lang), texto, nombre)


class SinAbreviaturaOCLP(unittest.TestCase):
    """En lo que ve el usuario se escribe «OpenCore Legacy Patcher», nunca «OCLP».
    (Las atribuciones de licencia y los comentarios del código no cuentan.)"""

    PATRON = re.compile(r"\bOCLP\b")

    def test_textos_del_motor(self):
        from resurgeboot import i18n
        for clave, valores in i18n.TEXTOS.items():
            for v in valores:
                self.assertNotRegex(v, self.PATRON, clave)

    def test_textos_de_la_interfaz(self):
        for idioma in ("es", "en"):
            resx = (ENGINE.parent / "ui" / "resources" / f"Strings.{idioma}.resx").read_text(encoding="utf-8-sig")
            for nombre, valor in re.findall(r'<data name="([^"]+)"[^>]*>\s*<value>(.*?)</value>', resx, re.S):
                self.assertNotRegex(valor, self.PATRON, nombre)

    def test_leeme_del_pendrive(self):
        from resurgeboot import pipeline
        texto = pipeline._readme_text(versions.get("ventura"), "iMac14,4", "2.5.1")
        self.assertNotRegex(texto, self.PATRON)
        self.assertIn("ni está afiliado a Dortania, a Acidanthera ni a Apple", texto)
        self.assertIn("not affiliated with Dortania, Acidanthera or Apple", texto)

    def test_base_de_datos(self):
        datos = json.loads((ENGINE / "data" / "models.json").read_text(encoding="utf-8"))
        def textos(x):
            if isinstance(x, dict):
                for v in x.values(): yield from textos(v)
            elif isinstance(x, list):
                for v in x: yield from textos(v)
            elif isinstance(x, str):
                yield x
        for s in textos(datos["modelos"]):
            self.assertNotRegex(s, self.PATRON)


@unittest.skipUnless((ENGINE / "vendor").exists(), "falta engine/vendor (python engine/tools/fetch_vendor.py)")
class MarcaVMM(unittest.TestCase):
    """
    Arreglo del error 303 / "No product found" (docs/VERIFICACION-PASO1.md, "Causa
    encontrada y arreglo"): el instalador de Apple acepta el Mac si el procesador
    dice ser una máquina virtual (bit 31 de ECX en CPUID hoja 1 = "VMM").
    El EFI debe llevar Kernel > Emulate > Cpuid1Data/Cpuid1Mask con ese bit.
    Comprobado en el Mac real: iMac14,4 instaló Ventura con esta marca.
    """
    ESPERADO = bytes.fromhex("00000000000000000000008000000000")   # byte 11 = ECX bit 31

    def construir(self, macos):
        import plistlib
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, "-X", "utf8", str(ENGINE / "resurgeboot_engine.py"), "efi",
                                "--modelo", "iMac14,4", "--macos", macos, "--salida", tmp],
                               capture_output=True, text=True, encoding="utf-8", timeout=180)
            msgs = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
            fin = [m for m in msgs if m["tipo"] == "fin"]
            self.assertTrue(fin and fin[-1]["ok"], r.stdout[-1500:] + r.stderr[-1500:])
            res = next(m for m in msgs if m["tipo"] == "resultado")
            with open(Path(tmp) / "usb_root" / "EFI" / "OC" / "config.plist", "rb") as f:
                emu = plistlib.load(f)["Kernel"]["Emulate"]
        return res, emu

    def comprobar(self, macos, oclp):
        res, emu = self.construir(macos)
        # OCLP se presenta sin el sufijo de pre-release ("3.0.0-rc.5" dice "3.0.0").
        self.assertEqual(res["efi"]["oclp_version"], oclp.split("-")[0])
        self.assertTrue(res["efi"]["vmm_cpuid"])
        self.assertEqual(bytes(emu["Cpuid1Data"]), self.ESPERADO)
        self.assertEqual(bytes(emu["Cpuid1Mask"]), self.ESPERADO)

    def test_con_oclp_estable(self):
        self.comprobar("ventura", versions.OCLP_STABLE)

    def test_con_oclp_beta(self):
        self.comprobar("tahoe", versions.OCLP_BETA)
