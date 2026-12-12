"""Confini tra moduli: le dipendenze vanno solo verso il basso (documento di architettura)."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "iip"

# pacchetto -> pacchetti di iip che NON puo' importare
FORBIDDEN = {
    "core": {"dal", "db", "api", "jobs", "engines", "analysis"},
    "dal": {"db", "api", "jobs", "engines", "analysis"},
    # I motori di calcolo ricevono dati gia' letti: niente database, rete o job.
    "engines": {"db", "api", "jobs", "analysis"},
    "db": {"api", "jobs", "engines", "analysis"},
    # La composizione legge dal database e chiama i motori; non dipende da job o API.
    "analysis": {"api", "jobs"},
    # L'analista AI interpreta risultati salvati: niente job ne' API.
    "ai": {"api", "jobs"},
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


def test_only_ai_talks_to_claude() -> None:
    for path in SRC.rglob("*.py"):
        if "ai" in path.parts:
            continue
        src = path.read_text()
        assert "import anthropic" not in src, f"{path.relative_to(SRC)} usa Claude fuori da iip.ai"


def test_engines_use_only_pure_dal_modules() -> None:
    """I motori leggono i modelli, la vista as-of, il punteggio di qualita' e l'universo
    point-in-time (funzioni pure), mai adapter o client di rete."""
    allowed = {
        "iip.dal.models",
        "iip.dal.asof",
        "iip.dal.quality",
        "iip.dal.universe",
        "iip.dal.news",
    }
    for path in (SRC / "engines").rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("iip.dal"):
                assert node.module in allowed, f"{path.relative_to(SRC)} importa {node.module}"
