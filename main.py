"""Point d'entrée de PaieDZ (utilisé aussi par PyInstaller)."""

import ctypes
import sys

from paie_dz.ui.app import run


def _enable_dpi_awareness() -> None:
    """Rend l'interface nette sur les écrans haute résolution Windows."""
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


if __name__ == "__main__":
    _enable_dpi_awareness()
    run()
