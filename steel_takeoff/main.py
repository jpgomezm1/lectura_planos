"""CLI entry point for the steel takeoff system."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# ── Color codes for console (ANSI) ────────────────────────────────────────────

_RESET = "\033[0m"
_BOLD = "\033[1m"
_DIM = "\033[2m"
_GREEN = "\033[32m"
_YELLOW = "\033[33m"
_RED = "\033[31m"
_CYAN = "\033[36m"
_BLUE = "\033[34m"


class _ColorFormatter(logging.Formatter):
    """Custom formatter that adds colors based on level and highlights key patterns."""

    _LEVEL_COLORS = {
        logging.DEBUG: _DIM,
        logging.INFO: "",
        logging.WARNING: _YELLOW,
        logging.ERROR: _RED,
        logging.CRITICAL: _RED + _BOLD,
    }

    def format(self, record: logging.LogRecord) -> str:
        color = self._LEVEL_COLORS.get(record.levelno, "")
        msg = super().format(record)

        # Highlight step headers
        if "PASO " in msg or "PIPELINE" in msg or "STEEL TAKEOFF" in msg or "FIN" in msg:
            return f"{_BOLD}{_CYAN}{msg}{_RESET}"
        # Highlight completions
        if "Completado en" in msg:
            return f"{_GREEN}{msg}{_RESET}"
        # Highlight file outputs
        if "  -> " in msg or "[XLSX]" in msg or "[CSV]" in msg or "[JSON]" in msg:
            return f"{_BLUE}{msg}{_RESET}"
        # Highlight errors/warnings
        if "[ERROR]" in msg:
            return f"{_RED}{_BOLD}{msg}{_RESET}"
        if "[WARNING]" in msg:
            return f"{_YELLOW}{msg}{_RESET}"

        return f"{color}{msg}{_RESET}" if color else msg


def setup_logging(debug: bool = False, log_dir: str = "") -> None:
    """Configure logging with colored console output and a plain-text log file."""
    level = logging.DEBUG if debug else logging.INFO

    # ── Console handler (colored) ───────────────────────────────────────────
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level)
    console_fmt = _ColorFormatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%H:%M:%S",
    )
    console.setFormatter(console_fmt)

    handlers: list[logging.Handler] = [console]

    # ── File handler (plain text, always DEBUG) ─────────────────────────────
    if log_dir:
        log_path = Path(log_dir) / "steel_takeoff.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(str(log_path), mode="w", encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_fmt = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)-30s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler.setFormatter(file_fmt)
        handlers.append(file_handler)

    logging.basicConfig(level=logging.DEBUG, handlers=handlers)

    # Reduce noise from external libraries
    for lib in ("fitz", "PIL", "httpx", "anthropic", "urllib3", "shapely"):
        logging.getLogger(lib).setLevel(logging.WARNING)


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Structural Steel Takeoff - Automated PDF Extraction",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Ejemplos:\n"
            "  python3 -m steel_takeoff --pdf planos.pdf\n"
            "  python3 -m steel_takeoff --pdf planos.pdf --debug\n"
            "  python3 -m steel_takeoff --pdf planos.pdf --output-dir ./resultados\n"
        ),
    )
    parser.add_argument(
        "--pdf", required=True,
        help="Ruta al archivo PDF de planos estructurales",
    )
    parser.add_argument(
        "--output-dir", default="",
        help="Directorio de salida (default: steel_takeoff/output/)",
    )
    parser.add_argument(
        "--debug", action="store_true",
        help="Modo debug: guarda JSONs intermedios y logging verbose",
    )
    parser.add_argument(
        "--floors", type=int, default=1,
        help="Override floor count (default: auto-detect from PDF, fallback: 1)",
    )

    args = parser.parse_args()

    # Load .env
    for env_candidate in [
        Path(__file__).parent / ".env",
        Path(__file__).parent.parent / ".env",
        Path.cwd() / ".env",
    ]:
        if env_candidate.exists():
            load_dotenv(str(env_candidate))
            break

    # Validate PDF path
    pdf_path = Path(args.pdf)
    if not pdf_path.exists():
        print(f"{_RED}ERROR: Archivo PDF no encontrado: {pdf_path}{_RESET}")
        return 1
    if pdf_path.suffix.lower() != ".pdf":
        print(f"{_RED}ERROR: El archivo no es un PDF: {pdf_path}{_RESET}")
        return 1

    # Setup output directory
    output_dir = args.output_dir or str(Path(__file__).parent / "output")

    # Setup logging (file always goes to output dir)
    setup_logging(debug=args.debug, log_dir=output_dir)
    logger = logging.getLogger(__name__)

    logger.info("")
    logger.info("PDF  : %s  (%.1f MB)", pdf_path.name, pdf_path.stat().st_size / 1_048_576)
    logger.info("OUT  : %s", Path(output_dir).resolve())
    logger.info("DEBUG: %s", "SI" if args.debug else "NO")
    logger.info("")

    # Run pipeline
    from .pipeline import run

    try:
        result = run(
            pdf_path=str(pdf_path),
            output_dir=output_dir,
            debug=args.debug,
            api_key=os.getenv("ANTHROPIC_API_KEY"),
            floors=args.floors,
        )

        # Final console summary
        errors = sum(1 for i in result.validation_issues if i.severity == "ERROR")
        warnings = sum(1 for i in result.validation_issues if i.severity == "WARNING")

        print(f"\n{_BOLD}{'=' * 55}{_RESET}")
        print(f"{_BOLD}{_CYAN}  RESULTADOS DEL TAKEOFF{_RESET}")
        print(f"{_BOLD}{'=' * 55}{_RESET}")
        print(f"  Items totales     : {_BOLD}{result.total_items}{_RESET}")
        print(f"  Tonelaje total    : {_BOLD}{result.total_tons:.2f} tons{_RESET}  ({result.total_tons * 2000:,.0f} lbs)")
        print(f"  Errores validacion: {_RED if errors else _GREEN}{errors}{_RESET}")
        print(f"  Warnings          : {_YELLOW if warnings else _GREEN}{warnings}{_RESET}")
        if result.api_calls_used:
            print(f"  AI API calls      : {result.api_calls_used}  (tokens: {result.api_tokens_used:,})")
        print(f"{_BOLD}{'-' * 55}{_RESET}")
        print(f"  {_BLUE}Archivos generados:{_RESET}")
        out_p = Path(output_dir)
        for f in sorted(out_p.iterdir()):
            if f.is_file() and not f.name.startswith("debug_"):
                size = f.stat().st_size
                if size > 1_048_576:
                    size_str = f"{size/1_048_576:.1f} MB"
                elif size > 1024:
                    size_str = f"{size/1024:.1f} KB"
                else:
                    size_str = f"{size} B"
                ext = f.suffix.upper().lstrip(".")
                print(f"    [{ext:>4}]  {f.name:<35}  {size_str:>10}")
        print(f"{_BOLD}{'=' * 55}{_RESET}\n")

        return 0

    except Exception as e:
        logger.error("Pipeline fallido: %s", e, exc_info=True)
        print(f"\n{_RED}{_BOLD}ERROR: {e}{_RESET}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
