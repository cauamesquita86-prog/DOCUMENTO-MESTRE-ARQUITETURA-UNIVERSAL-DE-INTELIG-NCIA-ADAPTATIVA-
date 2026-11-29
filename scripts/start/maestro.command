#!/usr/bin/env sh
# macOS: clique duas vezes no Finder (na primeira vez: botão direito > Abrir, por ser um script baixado).
# Faz o mesmo que maestro.sh e mantém a janela aberta se algo falhar.
cd "$(dirname "$0")" || exit 1
sh ./maestro.sh "$@" || { echo; echo "Algo falhou (mensagem acima). Pressione Enter para fechar."; read -r _; }
