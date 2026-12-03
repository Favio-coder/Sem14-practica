#!/usr/bin/env python3
"""Imprime el árbol del proyecto (sin node_modules, dist, .git, __pycache__ ni archivos ignorados)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OMITIR = {"node_modules", "dist", ".git", "__pycache__", ".agents", ".codex", "logs"}
RESUMIR = {"productos": "*.webp", "capturas": "*.png"}


def arbol(d, pref=""):
    hijos = sorted([p for p in d.iterdir() if p.name not in OMITIR and p.name != ".env"],
                   key=lambda p: (p.is_file(), p.name))
    for i, p in enumerate(hijos):
        rama = "└── " if i == len(hijos) - 1 else "├── "
        if p.is_dir() and p.name in RESUMIR:
            n = len(list(p.glob(RESUMIR[p.name])))
            print(f"{pref}{rama}{p.name}/  ({n} archivos {RESUMIR[p.name]})")
            continue
        print(f"{pref}{rama}{p.name}{'/' if p.is_dir() else ''}")
        if p.is_dir():
            arbol(p, pref + ("    " if i == len(hijos) - 1 else "│   "))


print(f"{ROOT.name}/")
arbol(ROOT)
