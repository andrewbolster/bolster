"""Every public loader that reads PxStat accepts ``force_refresh`` and hands it on.

The checks are structural (``inspect.signature`` and the AST), so they need no network and
catch a new PxStat-backed loader that forgets the parameter.
"""

import ast
import importlib
import inspect
from pathlib import Path
from unittest.mock import patch

import pytest

import bolster.data_sources as data_sources
from bolster.data_sources.nisra.pxstat import read_dataset

ROOT = Path(data_sources.__file__).parent


def _module_name(path: Path) -> str:
    return "bolster.data_sources." + path.relative_to(ROOT).with_suffix("").as_posix().replace("/", ".")


def _sibling_imports(tree: ast.Module, package: str) -> dict[str, tuple[str, str]]:
    """Map a locally bound name to ``(module, original name)`` for imports from sibling data-source modules."""
    out = {}
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom):
            continue
        if node.level:
            parent = package.rsplit(".", node.level - 1)[0] if node.level > 1 else package
            module = f"{parent}.{node.module}" if node.module else parent
        else:
            module = node.module or ""
        if module.startswith("bolster.data_sources."):
            for alias in node.names:
                out[alias.asname or alias.name] = (module, alias.name)
    return out


def _pxstat_backed_functions() -> dict[tuple[str, str], ast.FunctionDef]:
    """Top-level functions that reach ``read_dataset``, directly or through another loader.

    A function counts as reaching a target when it names it, so a dispatch table of loaders is
    followed as well as a plain call.
    """
    modules = {}
    for path in sorted(ROOT.rglob("*.py")):
        if path.name == "pxstat.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        name = _module_name(path)
        package = name if path.name == "__init__.py" else name.rsplit(".", 1)[0]
        functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        modules[name] = (functions, _sibling_imports(tree, package))

    reaching: set[tuple[str, str]] = set()

    def reaches(module: str, name: str) -> bool:
        if name == "read_dataset":
            return True
        functions, imports = modules[module]
        if name in functions:
            return (module, name) in reaching
        if name in imports:
            target_module, target_name = imports[name]
            return target_module in modules and (target_module, target_name) in reaching
        return False

    changed = True
    while changed:
        changed = False
        for module, (functions, _) in modules.items():
            for name, node in functions.items():
                if (module, name) in reaching:
                    continue
                names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
                if any(reaches(module, other) for other in names - {name}):
                    reaching.add((module, name))
                    changed = True
    return {key: modules[key[0]][0][key[1]] for key in sorted(reaching)}


BACKED = _pxstat_backed_functions()
PUBLIC = {key: node for key, node in BACKED.items() if not key[1].startswith("_")}


def _id(key: tuple[str, str]) -> str:
    return f"{key[0].removeprefix('bolster.data_sources.')}.{key[1]}"


def test_the_walk_finds_the_pxstat_loaders():
    assert len(PUBLIC) > 80
    assert ("bolster.data_sources.nisra.life_expectancy", "get_life_expectancy") in PUBLIC
    assert any(key[0].endswith("dental_services") for key in PUBLIC), "loaders that reach PxStat via _fps are followed"


@pytest.mark.parametrize("key", sorted(PUBLIC), ids=_id)
def test_public_pxstat_loader_accepts_force_refresh(key):
    module, name = key
    parameter = inspect.signature(getattr(importlib.import_module(module), name)).parameters.get("force_refresh")
    assert parameter is not None, f"{_id(key)} reads PxStat but has no force_refresh parameter"
    assert parameter.default is False
    assert parameter.kind in (parameter.POSITIONAL_OR_KEYWORD, parameter.KEYWORD_ONLY)


@pytest.mark.parametrize("key", sorted(BACKED), ids=_id)
def test_force_refresh_is_used_in_the_body(key):
    """Accepting the parameter and ignoring it is the bug this guards against."""
    node = BACKED[key]
    used = any(isinstance(n, ast.Name) and n.id == "force_refresh" for stmt in node.body for n in ast.walk(stmt))
    assert used, f"{_id(key)} accepts force_refresh but never uses it"


def test_read_dataset_signature():
    parameters = inspect.signature(read_dataset).parameters
    assert list(parameters)[:2] == ["matrix", "timeout"]
    assert parameters["force_refresh"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["force_refresh"].default is False
    assert parameters["cache_ttl_hours"].default == 24


class _Stop(Exception):
    pass


@pytest.mark.parametrize(
    ("module", "function", "args"),
    [
        ("nisra.life_expectancy", "get_life_expectancy", ("birth", "lgd")),
        ("nisra.school_enrolments", "get_enrolments", ()),
        ("nisra.school_enrolments", "get_equality_profile", ()),
        ("nisra.school_leavers", "get_latest_school_leavers", ()),
        ("nisra.claimant_count", "get_latest_claimant_count", ()),
        ("nisra.stillbirths", "get_latest_stillbirths", ()),
        ("nisra.deaths", "get_latest_deaths", ()),
        ("nisra.population_projections", "get_latest_projections", ()),
        ("nisra.economic_trade_statistics", "get_latest_data", ()),
        ("nisra.research_development", "get_latest_data", ()),
        ("nisra.racial_equality_indicators", "get_latest_racial_equality_indicators", ()),
        ("health_ni.diagnostic_waiting_times", "get_latest_diagnostic_waiting_times", ()),
        ("health_ni.cancer_waiting_times", "get_latest_cancer_waiting_times", ()),
        ("psni.hate_crime", "get_latest_hate_crime", ()),
    ],
)
def test_force_refresh_reaches_read_dataset(module, function, args):
    loader = getattr(importlib.import_module(f"bolster.data_sources.{module}"), function)
    with patch(f"bolster.data_sources.{module}.read_dataset", side_effect=_Stop) as read:
        for flag in (True, False):
            with pytest.raises(_Stop):
                loader(*args, force_refresh=flag)
            assert read.call_args.kwargs["force_refresh"] is flag
