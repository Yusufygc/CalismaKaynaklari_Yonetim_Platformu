"""Kod metrik esikleri (denetim bulgusu 15): `ast` ile olculur, ek bagimlilik yok.

`tests/test_architecture/test_metrics.py` bugunku asimlari kabul listesinde tutar; yeni asim ya da buyume testi kirar.
Elle calistirma: `python scripts/code_metrics.py` -> tum asimlari yazar.
"""
import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DIRS = ("tests/", "scripts/", "tools/", "migrations/", "video/", "scratch/", "dist/", "build/")
THRESHOLDS = {"file_lines": 500, "class_lines": 300, "methods": 20, "func_lines": 50, "params": 5, "cc": 10}

_BRANCHES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.Assert, ast.match_case)
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


def production_files() -> list[str]:
    # Henuz eklenmemis yeni dosyalar da olculur: asim commit'ten once yakalansin.
    tracked = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.py"], cwd=ROOT, text=True
    ).split()
    return [f for f in tracked if not f.startswith(EXCLUDED_DIRS) and not f.startswith("build_")]


def _own_nodes(func: ast.AST):
    """Fonksiyonun kendi govdesi; ic ice fonksiyon/sinif/lambda kendi olcusunu alir (radon gibi)."""
    stack = list(ast.iter_child_nodes(func))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, _SCOPES):
            stack.extend(ast.iter_child_nodes(node))


def cyclomatic(func: ast.AST) -> int:
    score = 1
    for node in _own_nodes(func):
        if isinstance(node, _BRANCHES):
            score += 1
        elif isinstance(node, ast.BoolOp):
            score += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            score += 1 + len(node.ifs)
    return score


def _measure_function(node: ast.AST) -> dict[str, int]:
    args = node.args
    # Keyword-only parametreler de sayilir: `*` eklemek esigi gecmenin yolu olmasin; asim kabul listesinde acikca durur.
    params = [a for a in args.posonlyargs + args.args + args.kwonlyargs if a.arg not in ("self", "cls")]
    return {
        "func_lines": node.end_lineno - node.lineno + 1,
        "params": len(params),
        "cc": cyclomatic(node),
    }


def _walk(tree: ast.AST, prefix: str, found: dict[str, dict[str, int]], path: str) -> None:
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.ClassDef):
            name = f"{prefix}{node.name}"
            methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            _record(found, f"{path}:{name}", {
                "class_lines": node.end_lineno - node.lineno + 1,
                "methods": len({m.name for m in methods}),  # Property getter/setter ciftleri tek metot sayilir
            })
            _walk(node, f"{name}.", found, path)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            name = f"{prefix}{node.name}"
            _record(found, f"{path}:{name}", _measure_function(node))
            _walk(node, f"{name}.", found, path)
        else:
            _walk(node, prefix, found, path)


def _record(found: dict[str, dict[str, int]], key: str, values: dict[str, int]) -> None:
    over = {metric: value for metric, value in values.items() if value > THRESHOLDS[metric]}
    if over:
        current = found.setdefault(key, {})
        for metric, value in over.items():
            current[metric] = max(value, current.get(metric, 0))


def violations(files: list[str] | None = None) -> dict[str, dict[str, int]]:
    """{"yol:Sinif.metot": {"metrik": deger}} -- yalnizca esigi asan olculer."""
    found: dict[str, dict[str, int]] = {}
    for path in files if files is not None else production_files():
        file_path = ROOT / path
        if not file_path.is_file():
            continue
        source = file_path.read_text(encoding="utf-8")
        _record(found, path, {"file_lines": len(source.splitlines())})
        _walk(ast.parse(source), "", found, path)
    return found


def _type_checking_nodes(tree: ast.AST) -> set[int]:
    guarded: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and "TYPE_CHECKING" in ast.unparse(node.test):
            guarded.update(id(child) for child in ast.walk(node))
    return guarded


def layer_imports(package: str, forbidden: tuple[str, ...]) -> dict[str, set[str]]:
    """{dosya: yasak ust paketler} -- `package` altinda calisma aninda yapilan importlar (`TYPE_CHECKING` sayilmaz)."""
    found: dict[str, set[str]] = {}
    for path in sorted((ROOT / package).rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        guarded = _type_checking_nodes(tree)
        for node in ast.walk(tree):
            if id(node) in guarded:
                continue
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                modules = [node.module]
            else:
                continue
            for module in modules:
                if module.split(".")[0] in forbidden:
                    found.setdefault(path.relative_to(ROOT).as_posix(), set()).add(module.split(".")[0])
    return found


if __name__ == "__main__":
    for key, metrics in sorted(violations().items()):
        sys.stdout.write(f"{key}: {metrics}\n")
