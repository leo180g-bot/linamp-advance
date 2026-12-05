# Linamp advance 7.0.0

Reproductor de audio para Linux con el aspecto y la distribución de Winamp.

- Python 3 + Tkinter (interfaz) + libVLC (audio) + SQLite (biblioteca)
- Biblioteca local, ecualizador, listas M3U/M3U8/PLS, radios/URLs, letras, red local (Samba/SFTP)
- Funciona sin internet (la búsqueda de letras sí usa internet cuando se solicita)

## Requisitos

- Debian / Ubuntu / Linux Mint (paquete `.deb`)
- Dependencias: `python3`, `python3-tk`, `python3-mutagen`, `python3-vlc`, `vlc`
- Recomendado para red local: `libglib2.0-bin`, `gvfs-backends`, `gvfs-fuse`

## Instalación

Descarga el paquete `linamp-advance_7.0.0_all.deb` desde este repositorio y ejecuta:

```bash
cd ~/Descargas   # o la carpeta donde quedó el archivo
sudo apt install ./linamp-advance_7.0.0_all.deb
```

Para reinstalar/actualizar:

```bash
sudo apt install --reinstall ./linamp-advance_7.0.0_all.deb
```

> Si descargas el archivo en `/mnt/...` y apt muestra el aviso `N: ... no pôde ser acessado pelo usuário '_apt'`, es solo un aviso: la instalación se realiza igual. Para evitarlo, copia el `.deb` a `/tmp` o a tu carpeta de descargas antes de instalar.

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
