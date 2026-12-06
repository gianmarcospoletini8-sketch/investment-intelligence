"""Confini tra moduli: le dipendenze vanno solo verso il basso (documento di architettura)."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "iip"

# pacchetto -> pacchetti di iip che NON puo' importare
FORBIDDEN = {
    "core": {"dal", "db", "api", "jobs"},
    "dal": {"db", "api", "jobs"},
    "db": {"api", "jobs"},
    "api": {"jobs"},
}


def imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("iip."):
            out.add(node.module.split(".")[1])
        elif isinstance(node, ast.Import):
            out |= {a.name.split(".")[1] for a in node.names if a.name.startswith("iip.")}
    return out


@pytest.mark.parametrize("package", sorted(FORBIDDEN))
def test_layer_boundaries(package: str) -> None:
    for path in (SRC / package).rglob("*.py"):
        bad = imports_of(path) & FORBIDDEN[package]
        assert not bad, f"{path.relative_to(SRC)} importa {bad}"


def test_only_dal_talks_to_network() -> None:
    for path in SRC.rglob("*.py"):
        if "dal" in path.parts:
            continue
        src = path.read_text()
        assert "import httpx" not in src, f"{path.relative_to(SRC)} usa la rete fuori dal DAL"
