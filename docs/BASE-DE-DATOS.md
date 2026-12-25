# Base de datos de modelos (`engine/data/models.json`)

El archivo se genera con `python engine/tools/build_models_db.py`. **No se edita a mano.** La interfaz (desplegables y búsqueda) y el motor (comprobaciones y avisos) leen este mismo archivo.

## De dónde sale cada dato

| Campo | Fuente |
|---|---|
| Lista de modelos (86) | `datasets/model_array.py` → `SupportedSMBIOS` de OCLP 2.5.1 y 3.0.0-rc.5 |
| Nombre comercial (inglés), años y tamaño | `docs/MODELS.md` de OCLP. Algunos identificadores tienen varios nombres, y todos sirven para buscar. Si el modelo no aparece ahí (solo MacBook4,1), se usa `Marketing Name` de `datasets/smbios_data.py`. |
| Nombre en español | Traducción con reglas fijas, en el formato de Apple en español: *principios / mediados / finales de*, *pulgadas*, coma decimal |
| `nativo_hasta` | `Max OS Supported` de `smbios_data.py` |
| Versión de OCLP por macOS | La estable 2.5.1 si soporta el modelo (hasta Sequoia). Si no, la 3.0.0-rc.5 (beta). |
| `necesita_ethernet` | Reglas de OCLP sobre qué Wi-Fi necesita root patch (`sys_patch/patchsets/hardware/networking/`). Ver más abajo. |
| `motivo_ethernet` / `motivo_ethernet_en` | El porqué de `necesita_ethernet`, en español e inglés (lo genera la misma regla). |
| `puerto_ethernet` | **No viene de OCLP.** Se deduce por familias a partir de las especificaciones técnicas de Apple. Ver más abajo. |
| `notas` | Columna "Additional info" de `docs/MODELS.md` (en inglés) |

## Regla de Ethernet

La instalación se hace desde la recuperación de macOS, donde no hay root patches. Si el Wi-Fi necesita un root patch en esa versión, no funcionará durante la instalación.

- **Broadcom BCM4331 / BCM43224 y Atheros** (`legacy_wireless.py`): necesitan root patch desde **Monterey**.
- **Broadcom BCM4360 / BrcmNIC** (`modern_wireless.py`): necesitan root patch desde **Sonoma**.
- **Sin Wi-Fi** (Xserve): necesitan Ethernet **siempre**.
- **"verificar"** cuando la regla no basta:
  - **Mac Pro 3,1, 4,1 y 5,1**: la tarjeta Wi-Fi puede faltar o haber sido cambiada.
  - **iMac19,1 y 19,2**: OCLP 3.0 los admite, pero su `smbios_data` no indica hasta qué versión los soporta Apple. Su chip Wi-Fi tampoco tiene regla en OCLP.

Como Sequoia es posterior a Sonoma, **con la versión recomendada casi todos los modelos necesitan Ethernet**. Con Ventura o anteriores, muchos no.

Nota: `docs/MONTEREY-DROP.md` de OCLP (antiguo) dice que BCM4331 y BCM43224 seguían funcionando en Monterey. El código actual de OCLP sí los parchea desde Monterey, y se ha seguido el código.

## Puerto Ethernet (dato a revisar)

- **iMac, Mac mini, Mac Pro y Xserve**: sí.
- **MacBook 4,1 a 7,1**: sí. **MacBook 8,1 y posteriores** (12" Retina): no.
- **MacBook Air**: no.
- **MacBook Pro 4,1 a 9,x** (sin Retina): sí. **10,1 y posteriores**: no.

Si el modelo no tiene puerto, el aviso indica que hace falta un adaptador USB o Thunderbolt a Ethernet.

## Versión recomendada

El enunciado pide recomendar "la más reciente soportada". Pero Tahoe solo existe en una versión beta de OCLP. Por eso **se recomienda la más reciente con OCLP estable** (Sequoia para casi todos) y Tahoe se ofrece marcada como beta. Las excepciones son MacBook4,1 y los iMac19,x, que solo tiene la 3.0.0-rc.5: para ellos se recomienda Tahoe. Cambiarlo es una línea en `build_models_db.py`.

## Búsqueda

Reglas en `engine/resurgeboot/models.py`:

1. Se ignoran mayúsculas y tildes, y la coma decimal equivale al punto (`21,5` = `21.5`, `iMac14,4` = `imac14.4`).
2. Todas las palabras buscadas tienen que coincidir dentro de **un mismo nombre** del modelo (o con su identificador). Así "Mid 2014" no encuentra un modelo que se llame "Late 2014" y también "Mid 2015".
3. Orden de los resultados: identificador exacto primero, luego los que empiezan igual y luego el resto, del más nuevo al más viejo.

Los casos de prueba están en `engine/tests/search_cases.json` y los comparten las pruebas de Python y las futuras de C#.
