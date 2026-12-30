# Linamp advance 7.1.65

Reproductor de audio para Linux con el aspecto y la distribución de Winamp.
Python 3 + Tkinter (interfaz) + libVLC (audio) + SQLite (biblioteca).
Funciona sin internet y en sistemas de 32 o 64 bits: todo sale de los paquetes de la distro.

## Novedades (7.1.65)

- Letras OSD: botones Recargar y Descargar.

## Novedades (7.1.64)

- Letras: botones "Descargar" y "Recargar" en la ventana de letras.

## Novedades (7.1.63)

- Letras en streaming: se guardan en caché temporal (~/.cache/linamp-advance/letras) y se limpian automáticamente tras 24 h sin uso.

## Novedades (7.1.62)

- Fix SoundCloud/Bandcamp: usa formatos de solo audio al resolver (evita selecciones de video inapropiadas).

## Novedades (7.1.61)

- Fix video pantalla completa: re-adjunta el video tras mapear la ventana (evita pantalla negra en algunos X11/WM).

## Novedades (7.1.60)

- Streaming: la ventana ahora también busca/reproduce SoundCloud y Bandcamp (además de YouTube/YouTube Music) vía yt-dlp.

## Novedades (7.1.59)

- Video: doble clic en el video para pantalla completa (Esc o doble clic para salir).

## Novedades (7.1.58)

- Fix video: desactiva decodificación por hardware en VLC (--avcodec-hw=none) para evitar cierres en equipos con VDPAU/VAAPI problemático.

## Novedades (7.1.57)

- Fix YouTube video: el resolver ahora prefiere formatos con video+audio (antes elegía solo audio).

## Novedades (7.1.56)

- Video YouTube/medios con video: se muestra embebido en el panel de visualización/caratula (VLC X11) cuando el medio tiene video.

## Novedades (7.1.55)

- YouTube: opción de sesión OAuth (YouTube Music/ytmusicapi) sin contraseña en la app (usa cuenta secundaria en navegador).

## Novedades (7.1.54)

- Fix YouTube: corrige error de sintaxis en el resolver y añade fallback al formato por defecto de yt-dlp.

## Novedades (7.1.53)

- Fix YouTube: mejor resolución de audio con yt-dlp (fallback de formatos) y errores visibles al reproducir.

## Novedades (7.1.52)

- YouTube Music/YouTube: nueva ventana para buscar y reproducir dentro de Linamp usando yt-dlp (requiere yt-dlp instalado).
- Motor de audio: resuelve URLs de YouTube/YouTube Music con yt-dlp al reproducir.

## Novedades (7.1.51)

- Fix Spotify: si el dispositivo guardado ya no existe (404 Device not found), reintenta en el dispositivo activo y refresca dispositivos.

## Novedades (7.1.50)

- Fix Spotify: búsqueda sin parámetro limit (evita 400 Invalid limit) y mejor detalle de error.

## Novedades (7.1.49)

- Fix Spotify: se quita `market=from_token` en búsqueda (causaba 403 Insufficient client scope).

## Novedades (7.1.48)

- Fix Spotify: reintento/compatibilidad en búsqueda (market from_token y fallback de limit) para evitar "Invalid limit".

## Novedades (7.1.47)

- Fix Spotify: límite de búsqueda ajustado/validado para evitar error "Invalid limit" en la Web API.

## Novedades (7.1.46)

- Spotify (Web API): nueva ventana para iniciar sesión, buscar (canciones/álbumes/playlists/artistas) y controlar reproducción en un dispositivo Spotify activo (p. ej. spotifyd/app oficial). Requiere cuenta Premium y Client ID de Spotify Developer.

## Novedades (7.1.45)

- Lanzador Spotify externo: también detecta ncspot (además de spotatui).

## Novedades (7.1.44)

- Spotify (spotatui): detección más flexible (PATH/flatpak) y opción para seleccionar ejecutable/AppImage manualmente.

## Novedades (7.1.43)

- Menú Ver: opción para abrir Spotify (spotatui) como app externa si está instalada.

## Novedades (7.1.42)

- Letras OSD: respeta la fuente y el tamaño configurados para letras (Ajustes).

## Novedades (7.1.41)

- Ajustes: corregido solapamiento de botones (Aceptar tapaba Importar).

## Novedades (7.1.40)

- Se eliminó Now Playing (carátula grande y letras) y su acceso de menú; se mantiene Letras OSD.

## Novedades (7.1.39)

- Letras OSD: estilo karaoke mejorado (resaltado palabra por palabra cuando hay tiempos por palabra, línea actual/siguiente).

## Novedades (7.1.38)

- Letras: más fuentes de descarga como respaldo (además de LRCLIB y lyrics.ovh): popcat y some-random-api.

## Novedades (7.1.37)

- Letras: nueva ventana OSD flotante (siempre arriba) estilo OSD Lyrics, con línea actual/siguiente sincronizada.

## Novedades (7.1.36)

- Letras: si existe un archivo .ttml (p. ej. estilo Spicy Lyrics) junto a la canción, se prioriza sobre .lrc/.vtt/.srt.

## Novedades (7.1.35)

- Corrección: el selector de tipo de visualización ahora muestra los modos nuevos (LEDs, Espejo, Radial).

## Novedades (7.1.34)

- Visualizaciones inspiradas en audioMotion-analyzer: nuevos modos LEDs (barras segmentadas), Espejo (reflejo) y Radial.

## Novedades (7.1.33)

- Visualizaciones reemplazadas por estilo tipo Kwybars: barras redondeadas (bass-center), gradiente suave y picos.

## Novedades (7.1.32)

- Visualizaciones: animación más rápida y reactiva.

## Novedades (7.1.31)

- Visualizaciones: se mueven solo durante la reproducción (reacción al ritmo/energía) y se quitó el modo mixto.

## Novedades (7.1.30)

- Visualización estilo cava: barras con gradiente vertical, picos (peak hold) y animación más suave.

## Novedades (7.1.29)

- Radios: opción "Buscar radios…" (radio-browser.info) para encontrar y agregar/reproducir radios.

## Novedades (7.1.28)

- Podcasts: se puede ordenar por fecha (más nuevo/más viejo) haciendo clic en la columna Fecha.

## Novedades (7.1.27)

- Podcasts: se muestra la fecha del episodio en la lista (parseo de pubDate/fecha en feeds RSS/Atom).

## Novedades (7.1.26)

- Corrección: carga de episodios de podcast y listas de radio en ventanas independientes (se usaba una función inexistente).

## Novedades (7.1.25)

- Podcasts/Radios: corrección al seleccionar fuente para que cargue episodios/listas correctamente.

## Novedades (7.1.24)

- Radios y Podcasts: al agregar fuentes se piden nombre y URL (y se muestran por nombre).

## Novedades (7.1.23)

- Podcasts (ventana independiente): se agregó búsqueda de podcasts (iTunes) y alta directa del feed.

## Novedades (7.1.22)

- Radios: las listas de radios vienen en blanco por defecto (el usuario agrega sus propias fuentes).

## Novedades (7.1.21)

- Radios y Podcasts en ventanas independientes (menú Archivo > Radios online… / Podcasts…), separados de la Biblioteca.
- Ajuste de estructura inspirado en Linamp-Advance Beta (Godot): acceso directo a radios/podcasts desde menú.

## Novedades (7.1.20)

- Letras (alineado con TTML/Spicy Lyrics): soporte de resaltado palabra por palabra cuando la letra sincronizada incluye tiempos por palabra (TTML con `<span begin=...>` o LRC mejorado `<mm:ss.xx>`).
- Sigue siendo compatible con letras por línea (.lrc/.vtt/.srt/.ttml) cuando no hay tiempos por palabra.

## Novedades (7.1.19)

- Letras (inspirado en opciones de personalización tipo Cadence): colores personalizables para texto, línea actual y fondo en Ajustes > Letras.
- Los colores de letras se aplican en Now Playing (carátula grande y letras) y en el panel de Letras.

## Novedades (7.1.18)

- Estabilidad: los bucles de sondeo de biblioteca, Abrir, red local y Ventana de información ya no se detienen ante un error inesperado.
- Estabilidad: se cancelan los bucles de visualización y del crossfade al cambiar de pista (evita consumo de CPU y volumen errático).
- Estabilidad: los hilos de metadatos/caratulas y exploración comprueban que la ventana siga abierta antes de actualizar la interfaz.
- Biblioteca: un escaneo sin archivos (montaje SMB caído o sin permisos) ya no borra la biblioteca completa.
- Corrección: «Reproducir a continuación» funcionaba solo si ya sonaba una pista.
- Corrección: el prefetch de letras se reactiva correctamente después de detenerlo.
- Seguridad: control web solo localhost rechaza peticiones con Origin externo (CSRF); el XML remoto con DTD/entidades se rechaza.
- Red: se cierran los descriptores del pseudoterminal si falla el montaje SMB.
- Metadatos: MusicBrainz respeta el límite de una petición por segundo.
- Descargas: se eliminan los archivos parciales de podcast y se limita el tamaño por episodio.
- Pruebas: las 10 suites (incluida una nueva de regresiones) pasan; se actualizaron las pruebas obsoletas de interfaz y menús.

## Novedades (7.1.17)

- Corrección: la ventana Acerca de y la versión interna de la app muestran correctamente la versión instalada.

## Novedades (7.1.16)

- Editor de etiquetas: en edición múltiple, la búsqueda online y de carátulas usa también la pista seleccionada como referencia (mejor coincidencia).
- Editor de etiquetas: búsqueda de metadatos con más resultados y mejor deduplicación.

## Novedades (7.1.15)

- Editor de etiquetas: búsqueda online de metadatos mejorada (combina MusicBrainz + iTunes y ordena por coincidencia).
- Editor de etiquetas: descarga de carátulas con más candidatos (Cover Art Archive, iTunes, TheAudioDB) y selector con vista previa.
- Editor de etiquetas: al editar varias canciones se puede elegir la pista desde el selector para cargar/editar sus datos.
- Etiquetas: mejor detección de artista/título/número desde el nombre del archivo cuando faltan metadatos.

## Novedades (7.1.14)

- Corrección: Now Playing detecta la canción actual al abrirse aunque ya esté sonando.
- Corrección: evita fallos cuando una pista no trae título/metadatos completos.
- Now Playing: se actualiza cuando la radio en streaming anuncia una nueva canción.
- Búsqueda online: se mejora la búsqueda de metadatos/caratulas (MusicBrainz + iTunes) y la descarga de carátulas.
- Etiquetas: cuando faltan metadatos, se infiere artista/título/número desde el nombre del archivo.

## Novedades (7.1.13)

- Control web local: corrige la visualización de la pista actual en `/api/status` (título/artista/álbum).
- Now Playing: evita suscripciones duplicadas al reabrir la ventana.
- Now Playing: evita que descargas de letras concurrentes pisen el resultado más reciente.

## Novedades (7.1.12)

- Now Playing: si la canción no tiene letra local, la descarga automáticamente al abrir/cambiar de pista y la muestra.
- Now Playing: nuevo botón **Actualizar letra** para reintentar/actualizar y recargar la letra en pantalla.
- Letras: se agregó guardado/descarga integrada (`descargar_y_guardar`) para guardar letras junto al audio cuando es posible.

## Novedades (7.1.11)

- Corrección de estabilidad: la prueba de biblioteca sin pantalla (`pruebas/prueba_biblioteca_sin_pantalla.py`) vuelve a pasar (ajuste del doble Tk de pruebas y del caso de prueba).
- Base de datos: validación más segura de `LIMIT` en consultas/listas inteligentes para evitar valores inválidos.
- Control web local: reforzado para uso solo en localhost (bind y comprobación de cliente local) y mejor persistencia del puerto configurado.
- Mantenimiento: revisión general del código y correcciones menores de consistencia.

## Novedades (7.1.10)

- Editor de etiquetas: mejor búsqueda en internet (MusicBrainz + iTunes) para nombre de canción, álbum y artista.
- Descarga de carátulas con selector y vista previa para evitar aplicar portadas incorrectas.
- Edición múltiple: permite elegir la canción dentro de la selección y guardar una sola o aplicar a todas.
- Sugerencia automática de artista/título/álbum desde el nombre del archivo cuando faltan etiquetas.

## Novedades (7.1.9)

- Menú **Ayuda > Guía / README…**: muestra el contenido de `README.md` dentro de la app.
- Modo compacto: ajuste para entrar en tamaño pequeño y volver al tamaño/layout normal al salir.
- Now Playing: carátula ajustable al panel y separador redimensionable entre carátula y letras.

## Novedades (7.1.8)

- **Now Playing (carátula grande y letras)**: ventana con carátula grande y letras sincronizadas.
- La carátula se ajusta al tamaño del panel y se puede redimensionar manualmente el área entre carátula y letras.
- Ajuste de sincronización de letras en Now Playing (`-0.5s`, `+0.5s`, `0`) guardado por pista.
- Now Playing detecta la canción actual al abrirse (aunque ya esté sonando).
- La fuente/tamaño/alineación de letras configurada en Ajustes se aplica también a Now Playing.
- Modo compacto: entra en tamaño pequeño y restaura el tamaño/ventanas normales al salir.
- Se unificó la visualización de letras en Now Playing (se quitó la sección separada de letras).

## Instalación

### Opción recomendada (Debian/Ubuntu/Mint, con actualizaciones por APT)

```bash
echo "deb [trusted=yes] https://leo180g-bot.github.io/linamp-advance stable main" | sudo tee /etc/apt/sources.list.d/linamp-advance.list
sudo apt update
sudo apt install linamp-advance
```

Actualizar luego con:

```bash
sudo apt update
sudo apt install --only-upgrade linamp-advance
```

### Opción manual (paquete .deb)

Descarga el `.deb` desde [Releases](https://github.com/leo180g-bot/linamp-advance/releases) (o desde los archivos del repo) y ejecuta:

```bash
sudo apt install ./linamp-advance_7.1.65_all.deb
```

### Opción manual (código fuente)

```bash
sudo apt install python3 python3-tk python3-mutagen python3-vlc vlc
git clone https://github.com/leo180g-bot/linamp-advance.git
cd linamp-advance
python3 main.py
```

### Dependencias (paquetes de la distro)

Debian / Ubuntu / Mint:
```bash
sudo apt install python3 python3-tk python3-mutagen python3-vlc vlc
```

Fedora:
```bash
sudo dnf install python3 python3-tkinter python3-mutagen python3-vlc vlc
```

Arch / Manjaro:
```bash
sudo pacman -S python tk python-mutagen python-vlc vlc
```

Para red local (Samba) se recomiendan además: `libglib2.0-bin`, `gvfs-backends` y `gvfs-fuse`.

## Uso rápido

```bash
linamp-advance
# o desde código fuente:
python3 main.py [archivos, carpetas, enlaces o listas .m3u]
```

1. Menú **Archivo > Elegir carpeta de música…** (o en Ajustes). La biblioteca se llena sola y vigila la carpeta (configurable).
2. Doble clic en una canción de la biblioteca (o arrástrala a la lista) para reproducirla.

## Características

### Reproducción
- Reproductor estilo Winamp (pantalla LCD, tiempo, título desplazable, kbps/kHz, mono/stereo).
- Controles: anterior, reproducir, pausa, detener, siguiente, abrir, volumen y barra de posición.
- Modos aleatorio y repetir (lista / una canción / apagado).
- Cola de reproducción y “reproducir a continuación”.
- Reanudar sesión (opcional).
- Crossfade configurable.
- Sleep timer.
- Historial reciente.
- Búsqueda global.

### Lista de reproducción
- Lista estilo Winamp (texto verde sobre fondo oscuro), pista actual resaltada.
- Arrastrar y soltar desde la biblioteca.
- Insertar canciones antes de una fila al soltar.
- Quitar con `Supr` (incluye teclado numérico).
- `Ctrl+A` para seleccionar todo.
- Menú contextual (clic derecho): reproducir, quitar, propiedades, abrir carpeta, copiar ruta, etc.
- Guardar/cargar listas (`.m3u`, `.m3u8`, `.pls`, `.xspf`).
- La lista y el estado se recuerdan al cerrar.

### Biblioteca
- Biblioteca local en SQLite (rápida y sin servidor).
- Categorías/vistas: Audio, Agregado recientemente, Carpetas, Géneros, etc.
- Búsqueda y orden por columnas.
- Paneles Artista/Álbum y vista por carpetas.
- Reescaneo y relectura de etiquetas.
- Favoritos y listas inteligentes (según configuración disponible).

### Ecualizador
- Ecualizador de 10 bandas (60 Hz a 16 kHz) + preamp (-12 a +12 dB).
- Activar/desactivar (ACT.).
- Presets incluidos y presets de usuario (guardar/eliminar/restablecer).
- Doble clic en un control para volver a 0 dB.

### Letras y Now Playing
- **Now Playing (carátula grande y letras)**: carátula, metadatos, controles, progreso y letras sincronizadas.
- Sincronización de letras con ajuste manual de offset por pista (`-0.5s/+0.5s/0`).
- Carga de letras locales (`.lrc/.txt`) y descarga en segundo plano (lista/biblioteca).
- Configuración de fuente/tamaño/alineación de letras desde Ajustes.

### Formatos, radios y red
- Reproduce archivos locales y streams (según soporte de VLC/codec).
- Abrir archivos, carpetas, enlaces/radios (`http/https/smb/ftp...`) y listas.
- Radios en línea (muestra “en vivo” y metadatos cuando están disponibles).
- Podcasts (fuentes guardadas/consulta).
- Red local (Samba/SMB, SFTP, etc. vía GVFS/gio): explorar, conectar, autenticación SMB.
- Las contraseñas SMB se guardan solo si el usuario lo marca (archivo local con permisos 600).

### Interfaz y extras
- Temas: Winamp (predeterminado), Oscuro y Claro.
- Ventanas/paneles acoplables y menú Ver para mostrar/ocultar.
- Modo compacto (mini reproductor).
- Visualización/caratula.
- Generador de listas.
- Control web local (opcional, para controlar desde navegador en el equipo).
- Integración MPRIS (según entorno).
- Transmisión por red local (LAN stream) configurable.
- Registro de mensajes/errores.

## Atajos

| Atajo | Acción |
|---|---|
| Ctrl+Espacio | reproducir / pausa |
| Ctrl+S | detener |
| Alt+Derecha / Alt+Izquierda | siguiente / anterior |
| Ctrl+Arriba / Ctrl+Abajo | volumen +5 / -5 |
| Ctrl+O / Ctrl+L | abrir archivos / abrir enlace |
| Ctrl+A | seleccionar todas las canciones (lista y biblioteca) |
| Ctrl+K | búsqueda global |
| Ctrl+R / Ctrl+Mayús+R | explorar red local / conectar a SMB |
| Ctrl+Shift+M | modo compacto |
| Clic derecho | menú de la canción |

## Estructura del proyecto

    main.py                  arranque y conexión de módulos
    nucleo/                  configuración, registro de errores, bus de eventos
    servicios/               motor_audio, base_datos, escaneo, etiquetas, listas, red, letras, etc.
    modulos/                 módulos de la interfaz (reproductor, biblioteca, lista, letras, etc.)
    interfaz/                temas, ventana principal y renderizado tipo Winamp
    pruebas/                 pruebas y utilidades sin pantalla

Los módulos no se importan entre sí: se comunican por el bus de eventos (`nucleo/eventos.py`).

## Datos del usuario

Se guardan en `~/.config/linamp-advance/`:
- `config.json` (configuración)
- `biblioteca.db` (biblioteca SQLite)
- `lista.json` (lista de reproducción)
- `redes.json` (credenciales SMB guardadas, opcional)
- `linamp.log` (registro)

## Pruebas

```bash
python3 pruebas/prueba_nucleo.py
python3 pruebas/prueba_biblioteca_sin_pantalla.py
python3 pruebas/prueba_funciones_nuevas.py
python3 pruebas/prueba_listas.py
python3 pruebas/prueba_abrir_y_radio.py
python3 pruebas/prueba_red_local.py
python3 pruebas/prueba_interfaz_winamp.py
python3 pruebas/prueba_menus_contextuales.py
python3 pruebas/vista_previa.py salida.png
```

## Licencia

Ver `LICENSE`.
