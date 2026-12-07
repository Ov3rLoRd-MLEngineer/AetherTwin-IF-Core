"""Simulateur de l'arbre de talents Retail : budget, liens, paliers, choix, retrait refusé."""


def _tree(currency=True):
    # classe : A (haut) -> B (2 rangs) -> C ; palier à la rangée de C (y 300) : 2 points plus haut
    # spé : S (choix entre deux talents) ; F offert par le jeu
    nodes = [
        {"id": 1, "x": 0, "y": 0, "max": 1, "rank": 1, "edges": [2], "currency": 7, "entries": [{"id": 11}]},
        {"id": 2, "x": 0, "y": 150, "max": 2, "rank": 0, "edges": [3], "currency": 7, "entries": [{"id": 21}]},
        {"id": 3, "x": 0, "y": 300, "max": 1, "rank": 0, "edges": [], "currency": 7, "entries": [{"id": 31}]},
        {"id": 4, "x": 3000, "y": 0, "max": 1, "rank": 0, "type": 2, "edges": [], "currency": 8,
         "entries": [{"id": 41}, {"id": 42}]},
        {"id": 5, "x": 3000, "y": 150, "max": 1, "rank": 1, "free": True, "edges": [], "currency": 8,
         "entries": [{"id": 51}]},
    ]
    tree = {"nodes": nodes, "gates": [{"node": 3, "spent": 2, "currency": 7}]}
    if currency:
        tree["currency"] = [{"id": 7, "max": 4}, {"id": 8, "max": 1}]
    return tree, {"class": nodes[:3], "hero": [], "spec": nodes[3:]}


def test_budget_links_and_gates() -> None:
    import trait_sim
    tree, parts = _tree()
    sim = trait_sim.TraitSim(tree, parts)
    assert sim.budget == {"class": 4, "hero": 0, "spec": 1}
    assert sim.left("spec") == 1                          # le rang offert ne coûte rien
    assert sim.blockers(3)                                # parent B pas au maximum, palier pas atteint
    assert sim.add(2) and not sim.add(3)                  # B 1/2 : C reste fermé
    assert sim.add(2) and sim.add(3)                      # B 2/2, 3 points plus haut : C s'ouvre
    assert not sim.add(1) and sim.left("class") == 0      # déjà au maximum, budget épuisé


def test_remove_refused_when_something_depends_on_it() -> None:
    import trait_sim
    tree, parts = _tree()
    sim = trait_sim.TraitSim(tree, parts)
    sim.add(2), sim.add(2), sim.add(3)
    assert not sim.remove(2)                              # C en dépend (lien et palier)
    assert sim.remove(3) and sim.remove(2) and sim.ranks[2] == 1
    assert not sim.remove(5)                              # rang offert par le jeu
    sim.clear()
    assert sim.ranks == {1: 0, 2: 0, 3: 0, 4: 0, 5: 1} and sim.changed()
    sim.reset()
    assert not sim.changed()


def test_choice_node_switches_talent() -> None:
    import trait_sim
    tree, parts = _tree()
    sim = trait_sim.TraitSim(tree, parts)
    assert sim.add(4) and sim.active[4] == 41
    assert sim.add(4) and sim.active[4] == 42 and sim.ranks[4] == 1      # second clic : l'autre talent


def test_budget_without_exported_currency_is_what_was_spent() -> None:
    import trait_sim
    tree, parts = _tree(currency=False)
    sim = trait_sim.TraitSim(tree, parts)
    assert sim.budget["class"] == 1 and sim.left("class") == 0
