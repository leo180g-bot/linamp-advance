# Linamp advance 7.0.13

Reproductor de audio para Linux con el aspecto y la distribución de Winamp.

- Python 3 + Tkinter (interfaz) + libVLC (audio) + SQLite (biblioteca)
- Biblioteca local, ecualizador, listas M3U/M3U8/PLS, radios/URLs, letras, red local (Samba/SFTP)
- Funciona sin internet (la búsqueda de letras sí usa internet cuando se solicita)
- Compatible con **32 y 64 bits** (`Architecture: all`, Python puro)

## Requisitos

- Debian / Ubuntu / Linux Mint
- Dependencias: `python3`, `python3-tk`, `python3-mutagen`, `python3-vlc`, `vlc`
- Recomendado para red local: `libglib2.0-bin`, `gvfs-backends`, `gvfs-fuse`

## Instalación (repositorio APT, recomendado)

Para recibir actualizaciones con `apt`:

```bash
echo "deb [trusted=yes] https://leo180g-bot.github.io/linamp-advance stable main" | sudo tee /etc/apt/sources.list.d/linamp-advance.list
sudo apt update
sudo apt install linamp-advance
```

Después, para actualizar:

```bash
sudo apt update
sudo apt upgrade
```

## Instalación manual (.deb)

```bash
wget https://github.com/leo180g-bot/linamp-advance/releases/download/v7.0.13/linamp-advance_7.0.13_all.deb
sudo apt install ./linamp-advance_7.0.13_all.deb
```

También puedes descargar el `.deb` desde la página de [Releases](https://github.com/leo180g-bot/linamp-advance/releases/latest).

> Si apt muestra el aviso `N: ... no pôde ser acessado pelo usuário '_apt'` al instalar desde `/mnt/...`, es solo un aviso (la instalación se realiza igual). Para evitarlo, instala desde `/tmp` o desde tu carpeta de descargas.

## Uso

```bash
linamp-advance
```

También aparece en el menú de aplicaciones como **Linamp advance**.

## Datos del usuario

La configuración y la biblioteca se guardan en `~/.config/linamp-advance/`:

- `config.json` (configuración)
- `biblioteca.db` (biblioteca)
- `lista.json` (lista de reproducción)
- `linamp.log` (registro)

## Licencia

Ver el archivo `LICENSE` en el código fuente del proyecto.
