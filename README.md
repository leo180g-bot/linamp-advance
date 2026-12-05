# Repositorio APT de Linamp advance

Usa este repositorio para instalar y recibir actualizaciones con `apt`.

## Instalar (una vez)

```bash
echo "deb [trusted=yes] https://leo180g-bot.github.io/linamp-advance stable main" | sudo tee /etc/apt/sources.list.d/linamp-advance.list
sudo apt update
sudo apt install linamp-advance
```

## Actualizar después

```bash
sudo apt update
sudo apt upgrade
```

> Nota: el repositorio no está firmado (`trusted=yes`). Es adecuado para uso personal/simple.
