# Linamp advance 7.1.5

Reproductor de audio para Linux con el aspecto y la distribución de Winamp.
Python 3 + Tkinter (interfaz) + libVLC (audio) + SQLite (biblioteca).
Funciona sin internet y en sistemas de 32 o 64 bits: todo sale de los paquetes de la distro.

## Instalar (Debian / Ubuntu / Mint)

### Opción recomendada: repositorio APT

Agregar el repositorio (una sola vez):

```bash
echo "deb [trusted=yes] https://leo180g-bot.github.io/linamp-advance stable main" | sudo tee /etc/apt/sources.list.d/linamp-advance.list
sudo apt update
sudo apt install linamp-advance
```

### Actualizar a una nueva versión

```bash
sudo apt update
sudo apt install --only-upgrade linamp-advance
```

Para comprobar qué versión quedaría instalada:

```bash
apt policy linamp-advance
```

### Opción manual: paquete `.deb`

También puedes descargar el `.deb` de la versión deseada desde este repositorio (o desde Releases) e instalarlo:

```bash
sudo apt install ./linamp-advance_7.1.5_all.deb
```

### Dependencias (otras distros / ejecución desde código)

Fedora:
```bash
sudo dnf install python3 python3-tkinter python3-mutagen python3-vlc vlc
```

Arch / Manjaro:
```bash
sudo pacman -S python tk python-mutagen python-vlc vlc
```

Para la red local (Samba) hacen falta además `libglib2.0-bin`, `gvfs-backends` y `gvfs-fuse`
(el `.deb` los recomienda). Con pip: `pip install -r requirements.txt` (igualmente hacen falta Tk y VLC).

## Usar

    python3 main.py [archivos, carpetas, enlaces o listas .m3u]

1. Menú Archivo > "Elegir carpeta de música…" (o en Ajustes). La biblioteca se llena sola y
   vigila la carpeta cada 30 s (configurable).
2. Doble clic en una canción de la biblioteca (o arrástrala a la lista) para reproducirla.

## El aspecto

Cuatro ventanas acopladas, como en Winamp:

- **Reproductor** (arriba a la izquierda): pantalla LCD con el tiempo, el título que se desplaza,
  kbps / kHz y mono / stereo; volumen; barra de posición; anterior, reproducir, pausa, detener,
  siguiente y abrir archivos; ALEAT. (aleatorio) y repetir (un clic: lista, otro: una canción, otro: no);
  EQ y PL muestran u ocultan el ecualizador y la lista.
- **Ecualizador** (debajo): 10 bandas (60 Hz a 16 kHz) y preamp de -12 a +12 dB; ACT. lo enciende;
  PRESETS abre los presets (Plano, Rock, Pop, Clásica, Jazz, Graves, Agudos, Graves y agudos, Dance,
  Techno, Reggae, Fiesta, Voz), guardar los tuyos, eliminar y restablecer. Doble clic en un control = 0 dB.
- **Lista** (arriba a la derecha): negra con texto verde, la canción que suena en blanco; botones
  AÑADIR, QUITAR, SELEC., MÁS y LISTA (aleatorio y repetir).
- **Biblioteca** (abajo): a la izquierda las categorías (Audio, Agregado recientemente, Carpetas,
  Géneros); a la derecha la búsqueda, los paneles Artista y Álbum (o el árbol de carpetas, como
  Strawberry) y las canciones con Artista, Álbum, Nº, Título, Año y Duración. Un clic en un encabezado
  ordena por esa columna (otro clic invierte el orden). Abajo: "N elementos [duración] [tamaño] en
  X s.".

Temas (Ajustes): **Winamp** (predeterminado), Oscuro y Claro; todos usan la misma distribución.
Menú Ver: mostrar u ocultar ventanas (el Registro de mensajes y errores arranca oculto).
No hay control de balance: libVLC no lo permite.

## Lista de reproducción

- **Arrastrar y soltar** canciones desde la biblioteca; sobre una fila se insertan antes de ella.
- **Supr** quita las canciones seleccionadas (también la tecla Supr del teclado numérico).
- **Ctrl+A** selecciona todas las canciones, en la lista y también en la biblioteca.
- **Clic derecho** (o la tecla de menú) sobre una canción abre su menú. En la **biblioteca**: Reproducir,
  Reproducir a continuación (justo después de la que suena), Agregar a la lista, Propiedades…, Abrir carpeta
  contenedora, Mostrar en Carpetas, Copiar la ruta y Seleccionar todo. En la **lista**: Reproducir, Quitar de la
  lista, Propiedades…, Abrir carpeta contenedora, Copiar la ruta y Seleccionar todo. Con varias canciones
  seleccionadas, el menú actúa sobre todas (Propiedades muestra un resumen). Un clic derecho sobre una canción
  sin seleccionar la selecciona primero.
- La lista, la canción marcada, el ecualizador, el orden y la vista de la biblioteca, el volumen,
  el tema, los modos aleatorio/repetir y el tamaño de la ventana se recuerdan al cerrar.

## Reproducir sin pasar por la biblioteca

Menú Archivo: lo que abres va directo a la lista y **no se agrega a la biblioteca**.
Abrir archivos (Ctrl+O), carpetas (memorias USB, discos, carpetas de red montadas), enlaces o
radios en línea (Ctrl+L: http, https, smb, ftp...) y listas .m3u / .m3u8 / .pls (de un archivo o de un
enlace; las transmisiones en vivo HLS se reproducen tal cual). También "Guardar lista como M3U8…".
Las radios muestran "en vivo" y la canción que anuncian. Desde el administrador de archivos:
clic derecho > "Abrir con Linamp advance", o `linamp-advance-python cancion.mp3 carpeta/ http://radio/live`.

## Red local (Samba y más)

- **Conectar a recurso SMB…** (Ctrl+Mayús+R): escribes la dirección (`192.168.68.120`,
  `smb://servidor/musica` o `\\servidor\musica`). Si el equipo exige autenticación aparece
  "Se requiere autenticación SMB": usuario (idealmente `DOMINIO;usuario`), contraseña y, si quieres,
  "Guardar la contraseña".
- **Explorar red local…** (Ctrl+R): ventana tipo administrador de archivos; "Buscar equipos" lista los
  equipos de la red. Doble clic entra a las carpetas o reproduce una canción; "Reproducir" y
  "Agregar a la lista" aceptan carpetas enteras.
- El usuario y el dominio se recuerdan. La contraseña solo se guarda si marcas la casilla, **sin cifrar**,
  en `~/.config/linamp-advance/redes.json` con permisos 600; "Olvidar contraseñas" la borra. Nunca va en
  la línea de comandos ni en los mensajes de error.
- Si añades música de la red a la lista y reinicias el programa, vuelve a conectar la carpeta
  (o ábrela antes en el administrador de archivos) para que suene.

## Atajos

| Atajo | Acción |
|---|---|
| Ctrl+Espacio | reproducir / pausa |
| Ctrl+S | detener |
| Alt+Derecha / Alt+Izquierda | siguiente / anterior |
| Ctrl+Arriba / Ctrl+Abajo | volumen +5 / -5 |
| Ctrl+O / Ctrl+L | abrir archivos / abrir enlace |
| Ctrl+A | seleccionar todas las canciones (lista y biblioteca) |
| Clic derecho | menú de la canción |
| Ctrl+R / Ctrl+Mayús+R | explorar red local / conectar a SMB |

## Los módulos

| Módulo | Archivo | Qué hace |
|---|---|---|
| Reproductor | modulos/reproductor.py | ventana principal tipo Winamp |
| Ecualizador | modulos/ecualizador.py | 10 bandas, preamp y presets |
| Lista de reproducción | modulos/lista_reproduccion.py | cola, arrastrar, Supr, se recuerda |
| Biblioteca | modulos/biblioteca.py | categorías, paneles, búsqueda, orden, carpetas |
| Abrir | modulos/abrir.py | archivos, carpetas, enlaces y listas fuera de la biblioteca |
| Red local | modulos/red_local.py | explorar Samba/SFTP, autenticación |
| Ajustes | modulos/ajustes_temas.py | tema, carpeta de música, vigilancia |
| Registro | modulos/registro_visor.py | mensajes y errores de todos los módulos |

## Estructura

    main.py                  solo arranca y conecta las piezas
    nucleo/                  configuración, registro de errores, bus de eventos
    servicios/               motor_audio, base_datos, escaneo, etiquetas, listas, red
    modulos/                 los módulos de la interfaz
    interfaz/                temas, ventana principal y las ventanas dibujadas a mano:
                             pintores.py (cómo se dibuja cada control), superficie.py (botones y
                             deslizadores), ventanas_winamp.py (reproductor y ecualizador)
    pruebas/                 pruebas sin pantalla y vista previa

Los módulos nunca se importan entre sí: se hablan por el bus de eventos (lista en
nucleo/eventos.py). Los controles de Winamp se dibujan con funciones que también pueden pintar en una
imagen, así se prueban sin abrir ventanas.

## Pruebas

    python3 pruebas/prueba_nucleo.py
    python3 pruebas/prueba_biblioteca_sin_pantalla.py
    python3 pruebas/prueba_funciones_nuevas.py
    python3 pruebas/prueba_listas.py
    python3 pruebas/prueba_abrir_y_radio.py
    python3 pruebas/prueba_red_local.py
    python3 pruebas/prueba_interfaz_winamp.py
    python3 pruebas/prueba_menus_contextuales.py
    python3 pruebas/vista_previa.py salida.png    # imagen de la ventana (necesita Pillow)

Datos del usuario: `~/.config/linamp-advance/` (config.json, biblioteca.db, lista.json, redes.json, linamp.log).
