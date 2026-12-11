"""Ontology-structure expansion for vaccine AE / cohort queries.

All three paper applications reuse the **full VO graph** illustrated in Figure 3:
``subClassOf`` ancestors + ``has_role`` (OntSim ``relation_neighborhood``), plus
descendants so parent-class queries retrieve child Materials. Siblings are off by
default (they jump across platforms and are not part of Fig 3).
"""

from __future__ import annotations

from functools import lru_cache

from ctr.vo_graph_sim import (
    children_closure,
    relation_neighborhood,
    sibling_nodes,
    subclass_closure,
)


@lru_cache(maxsize=4096)
def expand_query_vo_ids(
    vo_id: str,
    *,
    include_descendants: bool = True,
    descendant_depth: int = 3,
    include_ancestors: bool = True,
    include_roles: bool = True,
    include_siblings: bool = False,
) -> frozenset[str]:
    """VO id set for structure-aware filters (Fig-3 full graph by default).

    Full graph = ``relation_neighborhood`` (subclass ∪ roles) ∪ descendants.
    """
    root = str(vo_id or "").strip()
    if not root.startswith("VO_"):
        return frozenset()
    out = {root}
    # Fig 3 / OntSim neighborhood
    if include_ancestors or include_roles:
        out |= set(relation_neighborhood(root, use_roles=include_roles))
        if include_ancestors and not include_roles:
            out |= set(subclass_closure(root))
    if include_descendants:
        out |= set(children_closure(root, depth=descendant_depth))
    if include_siblings:
        out |= set(sibling_nodes(root))
    return frozenset(x for x in out if str(x).startswith("VO_"))


def family_from_structure(vo_id: str, seed_families: dict[str, str]) -> str:
    """Map VO id → family via full relation neighborhood (subclass + roles)."""
    root = str(vo_id or "").strip()
    if root in seed_families:
        return seed_families[root]
    for vid in subclass_closure(root):
        if vid in seed_families:
            return seed_families[vid]
    for vid in relation_neighborhood(root, use_roles=True):
        if vid in seed_families:
            return seed_families[vid]
    return "other"
