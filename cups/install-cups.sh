#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: sudo $0 <BLUETOOTH_MAC> [PRINTER_NAME] [RFCOMM_CHANNEL]"
  echo "Example: sudo $0 AA:BB:CC:DD:EE:FF Nelko-4x6 1"
  exit 1
fi

MAC="${1^^}"
PRINTER_NAME="${2:-Nelko-4x6}"
CHANNEL="${3:-1}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ $EUID -ne 0 ]]; then
  echo "Please run with sudo." >&2
  exit 1
fi

install -m 0755 -o root -g root "$SCRIPT_DIR/nelkobt" /usr/lib/cups/backend/nelkobt
lpadmin -p "$PRINTER_NAME" \
  -E \
  -v "nelkobt://${MAC}/${CHANNEL}" \
  -P "$SCRIPT_DIR/nelko-4x6.ppd" \
  -D "Nelko 4x6 Thermal Printer (Bluetooth)"

echo "Installed CUPS printer '$PRINTER_NAME' -> nelkobt://${MAC}/${CHANNEL}"
echo "Test with: lp -d $PRINTER_NAME label.pdf"
