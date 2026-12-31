#!/bin/sh
# Instala e ativa a coleta diária, seguida de backup, no systemd do usuário atual. Pode ser repetido.
set -eu
pasta=$(cd "$(dirname "$0")" && pwd)
projeto=$(cd "$pasta/../.." && pwd)
destino="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

case "$projeto" in
    *[[:space:]%\|\&\\]*) echo "ERRO: a pasta do projeto tem espaço ou símbolo não aceito: $projeto" >&2; exit 1 ;;
esac
if [ ! -x "$projeto/.venv/bin/python" ] || [ ! -f "$projeto/.env" ]; then
    echo "ERRO: crie antes o .venv e o .env (veja o README)." >&2
    exit 1
fi

mkdir -p "$destino"
for servico in hub-vagas.service hub-vagas-backup.service; do
    sed "s|@PROJETO@|$projeto|g" "$pasta/$servico" > "$destino/$servico"
done
cp "$pasta/hub-vagas.timer" "$destino/hub-vagas.timer"
systemctl --user daemon-reload
systemctl --user enable --now hub-vagas.timer
systemctl --user list-timers hub-vagas.timer --no-pager
