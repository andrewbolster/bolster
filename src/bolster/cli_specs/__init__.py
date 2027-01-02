"""Dataset specs, one module per command group, registered onto the CLI by :func:`register_all`."""

import importlib

import click

from bolster.cli_spec import register

GROUPS = {
    "dfc": "dfc",
    "cli": "general",
    "daera": "daera",
    "dfe": "dfe",
    "dfi": "dfi",
    "education": "education",
    "justice": "justice",
    "nisra": "nisra",
    "psni": "psni",
    "translink": "translink",
}


def register_all(root: click.Group) -> None:
    """Add every declared dataset to its command group (``general`` goes on the root group)."""
    for group, module in GROUPS.items():
        target = root if group == "cli" else root.commands[group]
        assert isinstance(target, click.Group), group
        register(target, *importlib.import_module(f".{module}", __name__).SPECS)
