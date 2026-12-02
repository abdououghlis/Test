"""Point d'entrée de PaieDZ (utilisé aussi par PyInstaller)."""

import ctypes
import sys


def _enable_dpi_awareness() -> None:
    """Rend l'interface nette sur les écrans haute résolution Windows."""
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def _selftest(report_path: str) -> int:
    """Vérifie que l'exécutable embarque bien tous ses composants (utilisé après compilation).

    Usage : PaieDZ.exe --selftest rapport.txt  -> code retour 0 si tout est présent.
    """
    lines, code = [], 0
    try:
        import tkinter

        root = tkinter.Tk()
        root.withdraw()
        lines.append(f"tkinter OK (Tk {tkinter.TkVersion})")
        import customtkinter
        import openpyxl
        import reportlab

        from paie_dz import paths
        from paie_dz.payroll_engine import TaxConfig

        TaxConfig.load(paths.resource_path("tax_config.json"))
        lines.append(f"customtkinter {customtkinter.__version__}, reportlab {reportlab.Version}, "
                     f"openpyxl {openpyxl.__version__}, tax_config.json OK")
        root.destroy()
    except Exception as exc:  # le rapport doit contenir la cause exacte
        lines.append(f"ECHEC : {type(exc).__name__}: {exc}")
        code = 1
    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return code


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        sys.exit(_selftest(sys.argv[2]))
    _enable_dpi_awareness()
    from paie_dz.ui.app import run

    run()
