"""Arbre syntaxique brut de NCKL : déclarations, éléments et valeurs."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class Str(str):
    """Chaîne entre guillemets."""


class Ident(str):
    """Identifiant ou mot de vocabulaire (minuscules)."""


class State(str):
    """État d'automate ou variable de motif (MAJUSCULES)."""


@dataclass(frozen=True)
class SRef:
    id: str
    locator: str | None = None


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple


@dataclass
class Item:
    kind: str  # field | attr | link | edge | binding | transition
    name: str | None
    value: Any
    line: int


@dataclass
class Decl:
    kind: str
    id: str | None
    line: int
    file: str
    label: str | None = None
    parent: str | None = None
    items: list[Item] = field(default_factory=list)
    extra: dict = field(default_factory=dict)
