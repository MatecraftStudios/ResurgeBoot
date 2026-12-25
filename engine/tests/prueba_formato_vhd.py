"""
prueba_formato_vhd.py - Lo llama prueba_formato_vhd.ps1. No lo ejecutes suelto.

Prepara SOLO el disco indicado (que debe ser virtual) con el mismo código que usa
ResurgeBoot en el pendrive: borrar, GPT, partición EFI, esperar al volumen, formatear
FAT32 las dos particiones, copiar un archivo en cada una y quitar las letras.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from resurgeboot import usb  # noqa: E402

numero, unique_id = int(sys.argv[1]), sys.argv[2]
disco = usb.find_and_check(numero, unique_id, True)   # True = permitir disco virtual
if disco["BusType"] != "File Backed Virtual":
    sys.exit("ABORTADO: el disco no es virtual.")
efi_mb, datos_mb = usb.layout_mb(disco["Size"])
partes = usb.format_drive(numero, efi_mb, datos_mb, unique_id)
for nombre, (particion, letra) in partes.items():
    print(f"RESULTADO_{nombre.upper()}={particion}:{letra}")
    (Path(f"{letra}:\\") / "prueba.txt").write_text(f"ResurgeBoot prueba {nombre}", encoding="ascii")
usb.finish_drive(numero, partes)
print("RESULTADO=OK")
