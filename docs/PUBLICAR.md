# Cómo publicar una versión de ResurgeBoot

Lista de pasos para sacar una versión nueva en GitHub. Nada de esto toca ningún disco.

## 1. Antes de compilar

1. **Número de versión** en el archivo `VERSION` (una sola línea):
   - versión de prueba: `0.1.0-beta.1`, `0.1.0-beta.2`...
   - versión normal: `0.1.0`

   Windows solo guarda la parte numérica (`0.1.0`) en las propiedades del `.exe`; la versión completa se ve en «Acerca de».
2. **Pruebas en Macs reales**: comprueba que `engine/data/verificado.json` tiene todos los resultados nuevos y ejecuta:
   ```powershell
   python engine/tools/tabla_verificado.py
   ```
3. **Versiones de OpenCore Legacy Patcher**: si Dortania ha publicado una nueva, actualizar es un cambio aparte (base de datos, pruebas y comprobar el EFI de todos los modelos). No se hace a la vez que una publicación.

## 2. Compilar y comprobar

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

Debe terminar con:

- todas las pruebas del motor en `OK`;
- `RESULTADO: OK` en la comprobación del motor empaquetado (EFI de todos los modelos con la marca VMM);
- la línea `SHA-256: ...` del ZIP.

Después:

1. Abre `dist\ResurgeBoot\ResurgeBoot.exe` en **Windows Sandbox** (un Windows limpio) y haz una creación en **modo simulación**.
2. Comprueba que `dist\ResurgeBoot\SHA256SUMS.txt` y `dist\ResurgeBoot-<versión>.zip.sha256` existen.
3. Opcional: busca las sumas de los `.exe` en [VirusTotal](https://www.virustotal.com/) y anota si algún antivirus da un falso positivo.

## 3. Publicar en GitHub

1. Confirma los cambios y crea una etiqueta con la versión:
   ```powershell
   git tag v0.1.0-beta.1
   git push origin main --tags
   ```
2. En GitHub → *Releases* → *Draft a new release*, elige la etiqueta.
3. Sube **dos archivos**: `ResurgeBoot-<versión>.zip` y `ResurgeBoot-<versión>.zip.sha256`.
4. Si es una versión de prueba (`-beta`), marca **«Set as a pre-release»**.
5. En la descripción, usa la plantilla de abajo.

## Plantilla de la descripción

```markdown
## ResurgeBoot <versión>

> Versión de prueba. Solo se ha probado en los Macs de la tabla. Lee el README antes de usarla.
> ResurgeBoot no es un proyecto oficial ni está afiliado a Dortania, a Acidanthera ni a Apple.

### Novedades
- ...

### Probado en Macs reales
(copia aquí la tabla de la sección «Pruebas en Macs reales» del README)

Cualquier otro modelo o versión está **sin probar**. Si lo pruebas, cuéntanos el resultado
con la plantilla «Resultado en un Mac».

### Comprobar la descarga
SHA-256 del ZIP: `<suma>`
(en PowerShell: `Get-FileHash .\ResurgeBoot-<versión>.zip -Algorithm SHA256`)

El programa todavía no está firmado: Windows SmartScreen puede avisar. Ver la sección
«Antivirus, SmartScreen y sumas de verificación» del README.

### Componentes incluidos
- OpenCore Legacy Patcher 2.5.1 y 3.0.0-rc.5 (Dortania)
- macrecovery y ocvalidate (OpenCorePkg, Acidanthera)

This product includes software developed by Dortania and OpenCore Legacy Patcher contributors.
```
