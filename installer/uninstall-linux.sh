#!/usr/bin/env bash
set -euo pipefail
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/twenty-questions"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/twenty-questions"
read -r -p "Also remove saved account, game data, and settings? [y/N] " answer
case "${answer:-N}" in
  y|Y|yes|YES)
    rm -rf -- "$CONFIG_DIR" "$DATA_DIR"
    echo "Player data removed."
    ;;
  *)
    echo "Player data kept."
    ;;
esac
