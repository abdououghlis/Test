"""Composants d'interface réutilisables (formulaires, tableaux, notifications)."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Callable

import customtkinter as ctk

from ..utils import fmt_number, is_valid_date, parse_float

FONT_TITLE = ("Segoe UI", 18, "bold")
FONT_SECTION = ("Segoe UI", 13, "bold")
FONT_LABEL = ("Segoe UI", 12)
ACCENT = "#1F4E79"


class Field:
    """Champ de formulaire typé : 'text', 'money', 'number', 'int', 'date', 'combo', 'check', 'textarea'."""

    def __init__(self, parent: Any, key: str, label: str, kind: str = "text", values: list[str] | None = None,
                 width: int = 220, required: bool = False, placeholder: str = "",
                 on_change: Callable[[], None] | None = None):
        self.key, self.label, self.kind, self.required = key, label, kind, required
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")
        if kind != "check":
            text = f"{label} *" if required else label
            ctk.CTkLabel(self.frame, text=text, font=FONT_LABEL, anchor="w").pack(fill="x")
        if kind == "combo":
            self.var = tk.StringVar(value=(values or [""])[0])
            self.widget = ctk.CTkComboBox(self.frame, values=values or [], variable=self.var, width=width,
                                          command=lambda _v: on_change() if on_change else None)
        elif kind == "check":
            self.var = tk.IntVar(value=0)
            self.widget = ctk.CTkCheckBox(self.frame, text=label, variable=self.var,
                                          command=on_change if on_change else None)
        elif kind == "textarea":
            self.var = None
            self.widget = ctk.CTkTextbox(self.frame, width=width, height=70)
        else:
            self.var = tk.StringVar()
            if kind == "date" and not placeholder:
                placeholder = "JJ/MM/AAAA"
            self.widget = ctk.CTkEntry(self.frame, textvariable=self.var, width=width, placeholder_text=placeholder)
        self.widget.pack(fill="x", pady=(2, 0))
        if on_change and self.var is not None and kind not in ("check",):
            self.var.trace_add("write", lambda *_: on_change())

    def grid(self, **kwargs: Any) -> "Field":
        self.frame.grid(**kwargs)
        return self

    def get(self) -> Any:
        if self.kind == "textarea":
            return self.widget.get("1.0", "end").strip()
        raw = self.var.get()
        if self.kind == "check":
            return int(raw)
        if self.kind in ("money", "number"):
            return parse_float(raw)
        if self.kind == "int":
            return int(parse_float(raw))
        return str(raw).strip()

    def set(self, value: Any) -> None:
        if self.kind == "textarea":
            self.widget.delete("1.0", "end")
            self.widget.insert("1.0", value or "")
            return
        if self.kind == "check":
            self.var.set(1 if value else 0)
        elif self.kind in ("money", "number", "int"):
            self.var.set("" if value in (None, "") else fmt_number(float(value)))
        else:
            self.var.set("" if value is None else str(value))

    def validate(self) -> str | None:
        """Retourne un message d'erreur ou None."""
        if self.kind in ("check", "textarea"):
            return None
        raw = str(self.var.get()).strip()
        if self.required and not raw:
            return f"Le champ « {self.label} » est obligatoire."
        if raw and self.kind == "date" and not is_valid_date(raw):
            return f"« {self.label} » : date invalide (format JJ/MM/AAAA)."
        if raw and self.kind in ("money", "number", "int"):
            cleaned = raw.replace(" ", "").replace(",", ".")
            try:
                if float(cleaned) < 0:
                    return f"« {self.label} » ne peut pas être négatif."
            except ValueError:
                return f"« {self.label} » doit être un nombre."
        return None


class Form:
    """Collection de champs disposés en grille."""

    def __init__(self) -> None:
        self.fields: dict[str, Field] = {}

    def add(self, field: Field) -> Field:
        self.fields[field.key] = field
        return field

    def values(self) -> dict[str, Any]:
        return {k: f.get() for k, f in self.fields.items()}

    def load(self, data: dict[str, Any]) -> None:
        for key, field in self.fields.items():
            if key in data:
                field.set(data[key])

    def errors(self) -> list[str]:
        return [e for e in (f.validate() for f in self.fields.values()) if e]


def section_title(parent: Any, text: str) -> ctk.CTkLabel:
    return ctk.CTkLabel(parent, text=text, font=FONT_SECTION, text_color=("#1F4E79", "#8AB4F8"), anchor="w")


def style_treeview() -> None:
    """Harmonise le ttk.Treeview avec le thème CustomTkinter courant."""
    style = ttk.Style()
    style.theme_use("clam")
    dark = ctk.get_appearance_mode() == "Dark"
    bg, fg, sel = ("#2b2b2b", "#eaeaea", "#1f6aa5") if dark else ("#ffffff", "#1a1a1a", "#cfe2f3")
    head_bg = "#1F4E79"
    style.configure("Treeview", background=bg, fieldbackground=bg, foreground=fg, rowheight=26,
                    font=("Segoe UI", 10), borderwidth=0)
    style.map("Treeview", background=[("selected", sel)], foreground=[("selected", "#ffffff" if dark else "#000000")])
    style.configure("Treeview.Heading", background=head_bg, foreground="#ffffff", font=("Segoe UI", 10, "bold"),
                    relief="flat")
    style.map("Treeview.Heading", background=[("active", "#2E75B6")])


def make_tree(parent: Any, columns: list[tuple[str, str, int, str]], height: int = 15) -> ttk.Treeview:
    """Crée un Treeview avec barre de défilement. columns = [(id, titre, largeur, ancrage)]."""
    container = ctk.CTkFrame(parent, fg_color="transparent")
    tree = ttk.Treeview(container, columns=[c[0] for c in columns], show="headings", height=height,
                        selectmode="browse")
    for cid, title, width, anchor in columns:
        tree.heading(cid, text=title)
        tree.column(cid, width=width, anchor=anchor, stretch=True)
    scroll = ctk.CTkScrollbar(container, command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    tree.container = container  # type: ignore[attr-defined]
    tree.tag_configure("odd", background="#f3f6fa" if ctk.get_appearance_mode() == "Light" else "#333333")
    return tree


def info(title: str, message: str, parent: Any = None) -> None:
    messagebox.showinfo(title, message, parent=parent)


def error(title: str, message: str, parent: Any = None) -> None:
    messagebox.showerror(title, message, parent=parent)


def confirm(title: str, message: str, parent: Any = None) -> bool:
    return messagebox.askyesno(title, message, parent=parent)
