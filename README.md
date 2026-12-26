# nelko-print

Print 4×6 shipping labels, PDFs, and PNGs directly to a **Nelko Bluetooth Thermal Label Printer** (such as the **PL70e-BT**) on Linux over Bluetooth Classic RFCOMM using native TSPL2 `BITMAP` commands—no proprietary app, no USB cable required.

Includes an **optional Ubuntu/CUPS Bluetooth backend** if you also want the printer to appear in your system `Ctrl+P` print dialog.

## Requirements

- Linux with Bluetooth Classic (`bluez` / `bluetoothctl`) and Python 3.10+ built with `AF_BLUETOOTH` (standard on Ubuntu)
- `Pillow` (`pip install Pillow` or `sudo apt install python3-pil`)
- `poppler-utils` for PDF support (`sudo apt install poppler-utils`)

## Installation

```bash
git clone https://github.com/babldev/nelko-print.git
cd nelko-print
pip install --user -e .
```

*(Ensure `~/.local/bin` is on your `PATH`, or run via `python3 -m nelko_print`.)*

## Quick Start

1. **Power on your Nelko printer and discover its Bluetooth MAC address:**
   ```bash
   nelko-print discover --save
   ```
   This scans for `PL70e` / `Nelko` printers and saves the Classic SPP MAC address to `~/.config/nelko-print/config.json`.

2. **Check connectivity without printing a label:**
   ```bash
   nelko-print status
   ```

3. **Print a 4×6 PDF or image:**
   ```bash
   nelko-print shipping-label.pdf
   nelko-print gift-tag.png --density 10
   ```

## Useful Options

```text
--mac AA:BB:CC:DD:EE:FF   Override saved MAC address (or set NELKO_MAC env var)
--density 0..15           Print darkness (default: 8)
--speed 1..6              Print speed (default: 4)
--copies N                Copies per page (default: 1)
--threshold 0..255        B&W cutoff for crisp text/barcodes (default: 140)
--dither                  Floyd-Steinberg dithering (better for photos)
--no-auto-rotate          Keep landscape orientation instead of rotating to 4x6
--preview out.png         Save the exact 203 DPI 1-bit bitmap preview
--dry-run                 Build payload without sending to the printer
```

## Optional: Add to Ubuntu System Printers (CUPS)

If you want `Ctrl+P` from Chrome, Firefox, or Document Viewer over Bluetooth:

1. Install `nelko-print` system-wide so CUPS can import it:
   ```bash
   sudo pip install .
   ```
2. Install the CUPS Bluetooth backend and 4×6 PPD with your printer's MAC address:
   ```bash
   sudo ./cups/install-cups.sh AA:BB:CC:DD:EE:FF Nelko-4x6 1
   ```
3. Select **Nelko-4x6** in Ubuntu's print dialog (paper size: `4 x 6 in Shipping Label`), or print from the terminal:
   ```bash
   lp -d Nelko-4x6 shipping-label.pdf
   ```

## How It Works

The Nelko PL70e-BT exposes a standard Bluetooth Classic Serial Port Profile (SPP, RFCOMM channel 1) and speaks **TSPL2**:
- Renders PDFs at native `203 DPI` (`pdftoppm -r 203`) and fits inputs onto `800 × 1200` dots (`100 bytes/row`, centered on the `812 × 1218` dot 4×6" label).
- Uses TSPL2 `BITMAP` polarity (`0` = black/heated dot, `1` = white/unheated dot) with a built-in safety check against accidentally sending an inverted all-black bitmap.

## License

MIT — see [LICENSE](LICENSE).
