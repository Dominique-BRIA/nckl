"""Diagnostics : erreurs et avertissements ramenés aux lignes NCKL."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(order=True)
class Diag:
    file: str
    line: int
    code: str
    severity: str  # error | warning | info
    msg: str
    entity: str | None = None

    def __str__(self) -> str:
        tag = {"error": "erreur", "warning": "avertissement", "info": "info"}[self.severity]
        who = f" [{self.entity}]" if self.entity else ""
        return f"{self.file}:{self.line}: {tag} {self.code}{who} : {self.msg}"


class Diags(list):
    def err(self, code, msg, file, line, entity=None):
        self.append(Diag(file, line, code, "error", msg, entity))

    def warn(self, code, msg, file, line, entity=None):
        self.append(Diag(file, line, code, "warning", msg, entity))

    def info(self, code, msg, file, line, entity=None):
        self.append(Diag(file, line, code, "info", msg, entity))

    @property
    def errors(self):
        return [d for d in self if d.severity == "error"]

    @property
    def warnings(self):
        return [d for d in self if d.severity == "warning"]
