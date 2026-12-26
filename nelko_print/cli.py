"""Command-line interface for nelko-print."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .bluetooth import detect_spp_channel, discover_printers, probe_printer, send_payload
from .config import get_config_path, resolve_channel, resolve_mac, save_config
from .tspl import build_tspl_page, load_input_pages


def _cmd_discover(args: argparse.Namespace) -> int:
    print(f"Scanning Bluetooth for Nelko printers ({args.timeout}s)...")
    devices = discover_printers(timeout_seconds=args.timeout)
    if not devices:
        print("No Nelko / PL70e printers found. Make sure the printer is powered on.")
        return 1

    for dev in devices:
        tag = " (BLE — use the non-LE device for RFCOMM)" if dev.is_le_only else " (SPP)"
        print(f"  {dev.mac}  {dev.name}{tag}")

    if args.save:
        classic = [d for d in devices if not d.is_le_only]
        chosen = classic[0] if classic else devices[0]
        channel = detect_spp_channel(chosen.mac, default=1)
        cfg_path = save_config({"mac": chosen.mac, "channel": channel, "name": chosen.name})
        print(f"Saved {chosen.name} ({chosen.mac}, ch {channel}) to {cfg_path}")

    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    mac = resolve_mac(args.mac)
    if not mac:
        print(
            "No printer MAC configured. Pass --mac XX:XX:XX:XX:XX:XX or run "
            "'nelko-print discover --save'.",
            file=sys.stderr,
        )
        return 2
    channel = resolve_channel(args.channel)
    print(f"Probing {mac} on RFCOMM channel {channel}...")
    try:
        resp = probe_printer(mac, channel=channel)
    except OSError as exc:
        print(f"Could not connect to {mac}: {exc}", file=sys.stderr)
        return 1

    if resp:
        print(f"Connected! Printer replied: {resp.decode('ascii', errors='replace').strip()}")
    else:
        print("Connected! (Printer accepted RFCOMM connection cleanly.)")
    return 0


def _cmd_print(args: argparse.Namespace) -> int:
    input_path = Path(args.file)
    pages = load_input_pages(input_path)

    prepared = []
    for idx, img in enumerate(pages, start=1):
        page = build_tspl_page(
            img,
            density=args.density,
            speed=args.speed,
            copies=args.copies,
            threshold=args.threshold,
            dither=args.dither,
            auto_rotate=not args.no_auto_rotate,
            allow_dark=args.allow_dark,
        )
        prepared.append(page)
        print(
            f"Page {idx}/{len(pages)}: 800x1200 1-bit "
            f"({len(page.tspl_payload)} bytes, {page.white_ratio * 100:.1f}% white)"
        )
        if args.preview:
            preview_path = Path(args.preview)
            if len(pages) > 1:
                preview_path = preview_path.with_stem(f"{preview_path.stem}-{idx}")
            page.image_bw.save(preview_path)
            print(f"Saved 1-bit preview: {preview_path}")

    if args.dry_run:
        print("Dry run complete; nothing sent to printer.")
        return 0

    mac = resolve_mac(args.mac)
    if not mac:
        print(
            "No printer MAC configured. Pass --mac XX:XX:XX:XX:XX:XX, set NELKO_MAC, "
            "or run 'nelko-print discover --save'.",
            file=sys.stderr,
        )
        return 2

    channel = resolve_channel(args.channel)
    payload = b"".join(p.tspl_payload for p in prepared)
    print(f"Sending {len(prepared)} page(s) ({len(payload)} bytes) to {mac} (ch {channel})...")
    send_payload(mac, payload, channel=channel)
    print("Done!")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nelko-print",
        description="Print 4x6 PDFs and images to a Nelko Bluetooth thermal label printer on Linux.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    # discover
    p_disc = sub.add_parser("discover", help="Scan Bluetooth for Nelko / PL70e printers")
    p_disc.add_argument("--timeout", type=int, default=6, help="Scan duration in seconds (default: 6)")
    p_disc.add_argument(
        "--save",
        action="store_true",
        help=f"Save the discovered printer MAC to {get_config_path()}",
    )
    p_disc.set_defaults(func=_cmd_discover)

    # status
    p_stat = sub.add_parser("status", help="Check Bluetooth RFCOMM connectivity without printing")
    p_stat.add_argument("--mac", help="Printer Bluetooth MAC address")
    p_stat.add_argument("--channel", type=int, help="RFCOMM channel (default: 1)")
    p_stat.set_defaults(func=_cmd_status)

    # print
    p_print = sub.add_parser("print", help="Print a PDF or image file")
    _add_print_args(p_print)
    p_print.set_defaults(func=_cmd_print)

    return parser


def _add_print_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("file", help="Path to PDF or image file (PNG, JPG, WEBP, etc.)")
    p.add_argument("--mac", help="Printer Bluetooth MAC address (or set NELKO_MAC / config.json)")
    p.add_argument("--channel", type=int, help="RFCOMM channel (default: 1)")
    p.add_argument("--density", type=int, default=8, help="Print darkness 0-15 (default: 8)")
    p.add_argument("--speed", type=int, default=4, help="Print speed 1-6 (default: 4)")
    p.add_argument("--copies", type=int, default=1, help="Number of copies per page (default: 1)")
    p.add_argument(
        "--threshold",
        type=int,
        default=140,
        help="Black/white threshold 0-255 when not dithering (default: 140)",
    )
    p.add_argument(
        "--dither",
        action="store_true",
        help="Use Floyd-Steinberg dithering (better for photos/grayscale; off by default)",
    )
    p.add_argument(
        "--no-auto-rotate",
        action="store_true",
        help="Do not automatically rotate landscape inputs to portrait 4x6",
    )
    p.add_argument(
        "--allow-dark",
        action="store_true",
        help="Bypass the safety check for very dark (>80%% black) labels",
    )
    p.add_argument(
        "--preview",
        metavar="PATH",
        help="Save the exact 203 DPI 1-bit bitmap preview to a PNG file",
    )
    p.add_argument("--dry-run", action="store_true", help="Render payload without connecting to printer")


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)

    # Allow convenient shorthand: `nelko-print label.pdf [flags...]`
    known_cmds = {"discover", "status", "print", "-h", "--help", "--version"}
    if args_list and args_list[0] not in known_cmds and not args_list[0].startswith("-"):
        args_list = ["print"] + args_list

    parser = build_parser()
    args = parser.parse_args(args_list)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
