"""
Simulateur de l'arbre de talents Retail (arbre de classe, de héros et de spécialisation) à partir de l'export de
l'addon (C_Traits : nœuds, liens, coût, points de chaque arbre et paliers).

Règles reprises du jeu :
- un nœud s'ouvre s'il n'a pas de parent (haut de l'arbre) ou si l'un de ses parents est au rang maximum ;
- un palier demande N points dépensés plus haut dans la même partie avant d'ouvrir les rangées suivantes ;
- chaque partie a son budget de points ; les rangs offerts par le jeu ne coûtent rien et ne s'enlèvent pas ;
- retirer un rang est refusé s'il rend un autre talent choisi inaccessible (comme en jeu).
Sans budget exporté (ancien addon), le budget d'une partie est ce que le personnage y a dépensé.
"""

from collections import Counter

PARTS = ("class", "hero", "spec")


class TraitSim:
    def __init__(self, tree, parts):
        """`parts` : {"class": [nœuds], "hero": [...], "spec": [...]} (voir tabs_talents.split_trait_tree)."""
        self.nodes, self.part = {}, {}
        for name, nodes in parts.items():
            for node in nodes:
                self.nodes[node["id"]] = node
                self.part[node["id"]] = name
        self.parents = {nid: [] for nid in self.nodes}
        for nid, node in self.nodes.items():
            for target in node.get("edges") or []:
                if target in self.parents:
                    self.parents[target].append(nid)
        self.free = {nid for nid, n in self.nodes.items() if n.get("free")}
        self.exported = {nid: int(n.get("rank") or 0) for nid, n in self.nodes.items()}
        self.ranks = dict(self.exported)
        self.active = {nid: n.get("active") or 0 for nid, n in self.nodes.items()}
        self.budget = self._budgets(tree)
        self.gates = self._gates(tree)

    # ------------------------------------------------------------------ lecture de l'export
    def _budgets(self, tree):
        maxima = {c.get("id"): int(c.get("max") or 0) for c in tree.get("currency") or [] if c.get("id")}
        out = {}
        for name in PARTS:
            ids = [nid for nid, p in self.part.items() if p == name]
            currencies = Counter(self.nodes[nid].get("currency") for nid in ids if self.nodes[nid].get("currency"))
            currency = currencies.most_common(1)[0][0] if currencies else None
            exported = sum(self.exported[nid] for nid in ids if nid not in self.free)
            out[name] = max(maxima.get(currency, 0), exported)
        return out

    def _gates(self, tree):
        gates = []
        for gate in tree.get("gates") or []:
            node = self.nodes.get(gate.get("node"))
            if node is not None and gate.get("spent"):
                gates.append((self.part[node["id"]], node.get("y", 0), int(gate["spent"])))
        return gates

    # ------------------------------------------------------------------ état
    def max_rank(self, nid):
        return int(self.nodes[nid].get("max") or 1)

    def spent(self, part, ranks=None, below_y=None):
        ranks = self.ranks if ranks is None else ranks
        return sum(
            r
            for nid, r in ranks.items()
            if self.part[nid] == part
            and nid not in self.free
            and (below_y is None or self.nodes[nid].get("y", 0) < below_y)
        )

    def left(self, part):
        return self.budget.get(part, 0) - self.spent(part)

    def blockers(self, nid, ranks=None):
        """Raisons pour lesquelles le nœud ne peut pas recevoir de point (liste vide : il est ouvert)."""
        ranks = self.ranks if ranks is None else ranks
        reasons = []
        parents = self.parents[nid]
        if parents and not any(ranks.get(p, 0) >= self.max_rank(p) for p in parents):
            reasons.append("Demande un talent relié au-dessus, au rang maximum")
        part, y = self.part[nid], self.nodes[nid].get("y", 0)
        for gate_part, gate_y, need in self.gates:
            if gate_part == part and y >= gate_y:
                have = self.spent(part, ranks, below_y=gate_y)
                if have < need:
                    reasons.append(f"Demande {need} points dépensés plus haut ({have} pour l'instant)")
        return reasons

    def _valid(self, ranks):
        return all(not self.blockers(nid, ranks) for nid, r in ranks.items() if r and nid not in self.free)

    # ------------------------------------------------------------------ actions
    def add(self, nid, entry=None):
        """Un point dans le nœud (et le choix `entry` pour un nœud à choix). True si accepté."""
        if nid not in self.nodes or nid in self.free:
            return False
        node = self.nodes[nid]
        entries = [e.get("id") for e in node.get("entries") or []]
        if self.ranks[nid] and len(entries) > 1 and self.max_rank(nid) == 1:
            return self.choose(nid)  # nœud à choix déjà pris : on passe à l'autre talent
        if self.ranks[nid] >= self.max_rank(nid) or self.left(self.part[nid]) <= 0 or self.blockers(nid):
            return False
        self.ranks[nid] += 1
        if entry or not self.active.get(nid):
            self.active[nid] = entry or (entries[0] if entries else 0)
        return True

    def choose(self, nid, entry=None):
        """Nœud à choix : prend `entry`, ou l'autre talent du nœud."""
        entries = [e.get("id") for e in self.nodes[nid].get("entries") or []]
        if len(entries) < 2:
            return False
        if entry is None:
            current = self.active.get(nid)
            entry = entries[(entries.index(current) + 1) % len(entries)] if current in entries else entries[0]
        self.active[nid] = entry
        return True

    def remove(self, nid):
        """Retire un point, sauf si un autre talent choisi en dépend (refusé, comme en jeu). True si retiré."""
        if nid not in self.nodes or nid in self.free or not self.ranks[nid]:
            return False
        trial = dict(self.ranks)
        trial[nid] -= 1
        if not self._valid(trial):
            return False
        self.ranks = trial
        return True

    def clear(self, part=None):
        """Vide une partie (ou tout l'arbre) ; les rangs offerts par le jeu restent."""
        for nid in self.ranks:
            if nid not in self.free and (part is None or self.part[nid] == part):
                self.ranks[nid] = 0

    def reset(self):
        """Revient aux talents du personnage."""
        self.ranks = dict(self.exported)
        self.active = {nid: n.get("active") or 0 for nid, n in self.nodes.items()}

    def changed(self):
        return self.ranks != self.exported
