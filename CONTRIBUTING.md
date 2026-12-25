# Cómo contribuir a ResurgeBoot

*[English below](#how-to-contribute-to-resurgeboot)*

ResurgeBoot no es un proyecto oficial ni está afiliado a Dortania, a Acidanthera ni a Apple. Los problemas de la app OpenCore-Patcher en sí van a su propio proyecto; aquí, solo lo que hace ResurgeBoot.

## 1. Contar cómo fue en tu Mac (lo más útil)

Abre un *issue* con la plantilla **«Resultado en un Mac»**, también si falló. Con cada resultado se añade una entrada en [`engine/data/verificado.json`](engine/data/verificado.json), y la aplicación lo muestra a todos:

| Lo que contaste | Nivel en la aplicación |
|---|---|
| Instalación completa y arranca sin pendrive | **probada** |
| La recuperación arranca y «Reinstalar macOS» encuentra macOS, pero no se completó | **probada en parte** |
| Se probó y no funcionó | **falló en pruebas** |

**No escribas el número de serie de tu Mac ni datos personales.**

## 2. Informar de un error en Windows

Plantilla **«Error de la aplicación en Windows»**. Copia el mensaje de error completo y di si el modo simulación estaba activado.

## 3. Cambiar el código

### Reglas de seguridad (obligatorias)

ResurgeBoot borra discos. Por eso:

- **Desarrolla y prueba en modo simulación** (casilla «Modo simulación»; el motor por línea de comandos simula siempre salvo que se le pase `--real`): hace todo menos escribir en el pendrive.
- **Para probar el formateo, usa discos virtuales** (`engine/tests/prueba_formato_vhd.ps1` y `engine/tests/prueba_vhd.ps1`).
- **Nunca pruebes escribiendo en un disco real** sin el permiso explícito de su dueño.
- No cambies las reglas que deciden qué discos se listan (solo extraíbles; nunca el disco del sistema ni discos fijos) sin pruebas en `ReglasDeDiscos` (`engine/tests/test_engine.py`).

### Compilar y probar

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

Para ejecutar solo las pruebas del motor, desde `engine\` (necesita haber compilado una vez, para tener `engine\vendor`):

```powershell
python -m unittest discover -s tests
```

### Normas del código

- **Comentarios para personas no técnicas**: explica *qué* hace cada parte y *por qué*, en español sencillo.
- **No inventes datos técnicos**: si un dato sale de Apple, de OpenCore Legacy Patcher o de otra fuente, cita de dónde.
- **Todos los textos, en español y en inglés**: los de la interfaz van en `ui/resources/Strings.es.resx` y `Strings.en.resx`; los del motor, en `engine/resurgeboot/i18n.py`. Hay pruebas que fallan si falta una traducción.
- **En lo que ve el usuario, escribe «OpenCore Legacy Patcher», no «OCLP».** También hay una prueba para eso.
- El código de Dortania y Acidanthera **no está en el repositorio**: `build.ps1` lo descarga en versiones fijas (`engine/tools/fetch_vendor.py`). No lo modifiques.

### Si has probado en un Mac real

1. Añade la prueba a `engine/data/verificado.json` (modelo, versión, nivel, método, fecha y resultado en los dos idiomas).
2. Ejecuta `python engine/tools/tabla_verificado.py` para actualizar la tabla de los README. Si se te olvida, una prueba automática lo detecta.

### Licencia

Al contribuir, aceptas que tu código se publique con la licencia BSD 3-Clause del proyecto ([LICENSE.txt](LICENSE.txt)).

---

# How to contribute to ResurgeBoot

ResurgeBoot is not an official project and is not affiliated with Dortania, Acidanthera or Apple. Problems with the OpenCore-Patcher app itself belong to its own project; here, only what ResurgeBoot does.

## 1. Tell us how it went on your Mac (most useful)

Open an issue with the **"Result on a Mac"** template, even if it failed. Each result becomes an entry in [`engine/data/verificado.json`](engine/data/verificado.json), and the app shows it to everyone: **tested** (full install, boots without the USB drive), **partly tested** (recovery boots and "Reinstall macOS" finds macOS, not completed) or **failed in tests**.

**Do not post your Mac's serial number or personal data.**

## 2. Report an error on Windows

Use the **"App error on Windows"** template. Copy the full error message and say whether simulation mode was on.

## 3. Change the code

### Safety rules (mandatory)

- **Develop and test in simulation mode** (the "Simulation mode" box; the command-line engine always simulates unless given `--real`): it does everything except writing to the USB drive.
- **To test formatting, use virtual disks** (`engine/tests/prueba_formato_vhd.ps1`, `engine/tests/prueba_vhd.ps1`).
- **Never test by writing to a real disk** without its owner's explicit permission.
- Do not change the rules that decide which disks are listed (removable only; never the system disk or fixed disks) without tests in `ReglasDeDiscos`.

### Build and test

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

Engine tests only, from `engine\` (build once first, to get `engine\vendor`): `python -m unittest discover -s tests`.

### Code rules

- **Comments for non-technical people**: explain *what* each part does and *why*.
- **Do not make up technical data**: cite the source.
- **Every text in Spanish and English** (`ui/resources/*.resx`, `engine/resurgeboot/i18n.py`). Tests fail if a translation is missing.
- **In user-visible text, write "OpenCore Legacy Patcher", not "OCLP".**
- Dortania and Acidanthera code is **not in the repository**: `build.ps1` downloads pinned versions. Do not modify it.

### If you tested on a real Mac

Add the test to `engine/data/verificado.json` and run `python engine/tools/tabla_verificado.py`.

### License

By contributing, you agree that your code is published under the project's BSD 3-Clause license ([LICENSE.txt](LICENSE.txt)).
