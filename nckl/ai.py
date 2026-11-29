"""Le fournisseur d'IA, derrière une interface — et sous plafond.

Pourquoi cette barrière existe
------------------------------
L'IA est le seul poste de dépense du projet, et le seul endroit où les cours des
enseignants sortiraient de chez vous. Les deux raisons imposent la même
discipline : un seul point de passage, un plafond, un journal, et rien par
défaut.

Trois règles tenues par le code, pas par la bonne volonté :

1. **Aucun appel n'a lieu sans `--ia`.** Le fournisseur par défaut ne parle à
   personne et ne renvoie rien.
2. **Un plafond d'appels par document**, passé lui aussi en ligne de commande.
   Dépassé, on s'arrête : un cours mal découpé ne peut pas vider un quota.
3. **L'IA ne produit que du `proposed`** (décision D8). Elle ne peut pas valider,
   et ce que la validation automatique refuse n'est pas proposé.

Avant de brancher un fournisseur, lisez ses conditions sur la réutilisation des
contenus envoyés : ces cours ne vous appartiennent pas, ils appartiennent aux
enseignants. C'est une question de droit, pas de réglage.
"""
from __future__ import annotations

import os
from typing import Protocol

from .model import Model


class Provider(Protocol):
    """Ce qu'un fournisseur doit savoir faire, et rien de plus.

    Il reçoit un passage et la liste des familles possibles ; il rend soit une
    décision (`family`), soit rien. Il ne rédige pas de NCKL : c'est le code
    local qui écrit, pour que la forme reste sous notre contrôle.
    """

    name: str

    def classify(self, passage: str, label: str, families: list[tuple[str, str]]) -> str | None:
        ...


class NullProvider:
    """Le fournisseur par défaut : il ne parle à personne.

    Son existence n'est pas un bouchon en attendant mieux. C'est le comportement
    correct quand personne n'a décidé d'envoyer des cours à un tiers.
    """

    name = "aucun"

    def classify(self, passage, label, families):
        return None


class EnvProvider:
    """Gabarit pour un vrai fournisseur, à compléter le jour venu.

    Il lit sa clé dans l'environnement et refuse de fonctionner sans. L'appel
    réseau lui-même n'est volontairement pas écrit : le brancher est une
    décision à prendre après avoir lu les conditions d'utilisation, pas un
    détail d'implémentation à laisser traîner dans le dépôt.
    """

    name = "environnement"

    def __init__(self, env_var: str = "NCKL_AI_KEY"):
        self.key = os.environ.get(env_var)
        if not self.key:
            raise RuntimeError(
                f"{env_var} n'est pas définie : aucun appel ne sera fait. "
                "Définissez-la, et vérifiez d'abord les conditions de réutilisation "
                "des contenus envoyés par le palier gratuit.")

    def classify(self, passage, label, families):  # pragma: no cover - non branché
        raise NotImplementedError(
            "Branchez ici l'appel au fournisseur. Il doit : n'envoyer que le passage "
            "et la liste des familles, ne rien renvoyer d'autre qu'un identifiant de "
            "famille de cette liste, et être journalisé.")


_PROVIDER: Provider = NullProvider()


def set_provider(p: Provider) -> None:
    global _PROVIDER
    _PROVIDER = p


def get_provider() -> Provider:
    return _PROVIDER


def resolve_ambiguous(ambiguous: list, m: Model, domain: str, source: str) -> list:
    """Soumet les passages ambigus au fournisseur, sous plafond, et rend des propositions.

    La liste reçue est déjà tronquée au plafond par l'appelant. Chaque
    proposition issue d'ici porte l'étiquette « ia » : on doit pouvoir compter
    ce que l'IA a coûté et relire en priorité ce qu'elle a écrit.
    """
    from .ingest import Proposal, slug

    provider = get_provider()
    families = [(f.id.split(".", 1)[1], f.label + " — " + (f.question or ""))
                for f in m.families.values() if f.domain == domain]
    out = []
    for a in ambiguous:
        fam = provider.classify(a.quote, a.label, families)
        if not fam or fam not in {f for f, _ in families}:
            continue
        nid = f"{domain}.{slug(a.label)}"
        if nid in m.entities:
            continue
        out.append(Proposal(
            "notion",
            "\n".join([
                f"NOTION {nid} : {domain}.{fam} {{",
                f'  name: "{a.label}"',
                f'  definition: "{a.quote[:280]}"',
                f'  source: [{source}@"page {a.page}"]',
                "  status: proposed",
                "}",
            ]),
            a.label,
            f"famille « {fam} » proposée par le fournisseur « {provider.name} » "
            "sur un passage que les règles n'ont pas tranché",
            a.page, a.quote, "basse", nid=nid, tags=["ia"]))
    return out
