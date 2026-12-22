# CatsDowwn

Descargador asíncrono por lotes para The Cat API con descargas reanudables, historial en SQLite e interfaz de progreso en la terminal.

[English](README.md) | Español

![Salida de terminal de catsdl.py --help](docs/assets/terminal.png)

## Contenido

- [Qué hace](#qué-hace)
- [Tecnologías](#tecnologías)
- [Requisitos](#requisitos)
- [Instalación](#instalación)
- [Uso](#uso)
- [Configuración](#configuración)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Limitaciones y uso responsable](#limitaciones-y-uso-responsable)
- [Aviso de IA](#aviso-de-ia)
- [Descargo de responsabilidad](#descargo-de-responsabilidad)
- [Estado](#estado)
- [Licencia](#licencia)

## Qué hace

Descargador asíncrono por lotes para [The Cat API](https://thecatapi.com/).
Obtiene imágenes de gatos de forma concurrente con un patrón productor/consumidor,
registro de historial en SQLite, descargas reanudables y una interfaz de progreso
en la terminal hecha con `rich`.

Úsala para mantener una colección local de referencia de fotos de gatos, para
respaldar imágenes que ya habías descargado, o para estudiar y probar clientes
HTTP asíncronos.

Este proyecto es una adaptación de `dowwn.py`, un descargador asíncrono de
Rule34, para The Cat API con un conjunto de funcionalidades más simple.

## Tecnologías

- Python 3.11+
- `aiohttp` y `aiofiles` para HTTP asíncrono y E/S de archivos
- `rich` para la salida de progreso en la terminal
- SQLite para el historial de descargas

## Requisitos

- Python >= 3.11
- Dependencias: `aiohttp`, `aiofiles`, `rich` (ver la cabecera de metadatos uv
  en `catsdl.py`)

## Instalación

```bash
git clone https://github.com/Violet2Luna/CatsDowwn.git
cd CatsDowwn

# Recomendado: uv lee los metadatos del script inline en catsdl.py
uv run catsdl.py --help

# O con un entorno virtual normal
python -m venv .venv
source .venv/bin/activate
pip install aiohttp aiofiles rich
python catsdl.py --help
```

## Uso

```bash
uv run catsdl.py                      # descarga infinita
uv run catsdl.py -n 200               # descargar 200 gatos
uv run catsdl.py -b beng              # raza específica (breed_id)
uv run catsdl.py -w 40 -n 500         # 40 workers, 500 imágenes

# O con pip
pip install aiohttp aiofiles rich
python catsdl.py -n 100
```

| Opción | Por defecto | Descripción |
| --- | --- | --- |
| `-n N` | sin límite | Detener tras N descargas exitosas. |
| `-b, --breed ID` | todas las razas | Filtrar por id de raza, p. ej. `beng`, `pers`, `siba`. |
| `-w, --workers N` | `40` | Workers de descarga concurrentes. |
| `-h, --help` | | Mostrar la ayuda. |

`Ctrl+C` (`SIGINT`) / `SIGTERM` detienen la ejecución de forma limpia: las
transferencias en curso se cancelan, los archivos terminados se quedan en
`Downloads/` y el historial se guarda en `Downloads/history.db`.

## Configuración

Copia `.env.example` a `.env` y coloca tu clave de API:

```bash
cp .env.example .env
# Edita .env y agrega tu clave de The Cat API
```

| Variable | Por defecto | Descripción |
| --- | --- | --- |
| `x-api-key` | vacío (anónimo) | Tu clave de The Cat API. Es opcional: sin ella la herramienta funciona de forma anónima, con el límite de velocidad anónimo más bajo. |

Consigue una clave gratuita en <https://thecatapi.com/>. Nunca subas `.env` al
repositorio.

El resto de ajustes están en `src/config.py` (`CONFIG`): cantidad de workers,
número de reintentos, timeouts, tamaño de chunk, tamaño de la cola y las rutas
`Downloads/` y `.cache/`.

## Estructura del proyecto

```text
catsdl.py          # punto de entrada
src/
  config.py        # CONFIG, tema, consola
  db.py            # manejador del historial en SQLite
  utils.py         # logging, credenciales, validación de archivos
  downloader.py    # motor asíncrono productor/consumidor
  cli.py           # parsing de argumentos y main()
docs/assets/terminal.png # captura de terminal usada en este README
Downloads/         # imágenes descargadas (en .gitignore)
.cache/            # archivos temporales durante la descarga (en .gitignore)
```

## Limitaciones y uso responsable

Esta herramienta descarga imágenes de gatos disponibles públicamente en The Cat
API. Está pensada únicamente para uso personal/educativo. Respeta los límites de
velocidad y los términos de servicio de la API. No la uses para hacer scraping ni
redistribuir contenido del que no tengas derechos. La herramienta incluye lógica
de reintento con backoff exponencial para ser un buen consumidor de la API.

Los archivos se guardan como `cat_<id>.<ext>`, aceptando `.jpg`, `.jpeg`, `.png`
y `.gif`; cualquier otra extensión se guarda como `.jpg`. Una descarga que no
parece una imagen (página HTML de error, archivo vacío) se descarta en lugar de
guardarse.

## Aviso de IA

Este proyecto fue creado mediante "vibe coding" con ayuda de herramientas de inteligencia artificial generativa (modelos de lenguaje / agentes de programación). El código puede contener errores, ineficiencias o problemas de seguridad y no ha sido auditado profesionalmente. Revisa el código antes de ejecutarlo y úsalo bajo tu propia responsabilidad.

## Descargo de responsabilidad

Esta herramienta se proporciona únicamente con fines personales, educativos y de investigación. El autor no apoya ni fomenta la infracción de derechos de autor, el incumplimiento de los Términos de Servicio de ningún sitio o plataforma, el acceso no autorizado a sistemas o datos, ni ninguna actividad ilegal. Eres el único responsable del uso que le des a este software y de cumplir las leyes aplicables y los términos de cualquier servicio con el que interactúes. Úsala solo con contenido, cuentas y sistemas que sean tuyos o para los que tengas permiso explícito. El software se entrega "tal cual", sin garantía de ningún tipo, y el autor no se hace responsable por mal uso ni por daños.

## Estado

Proyecto personal / experimental. Sin garantías. Sin soporte.

## Licencia

MIT. Consulta [LICENSE](LICENSE).
