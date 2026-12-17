"""Verwandte Stücke und Ketten müssen bei gleichen Daten gleich bleiben, unabhängig vom Zufall der Mengen in Python."""
import os
import subprocess
import sys

CODE = """
import networkx as nx, random
from ea_print.chains import communities
rnd = random.Random(3)
g = nx.Graph()
for i in range(400):
    a, b = rnd.randrange(120), rnd.randrange(120)
    if a != b:
        g.add_edge(f"EA_{a}", f"EA_{b}", weight=1.0)
h = nx.Graph(); h.add_nodes_from(set(g)); h.add_edges_from(g.edges(data=True))
print(sorted(sorted(c) for c in communities(h, 1.0, 20, 7)))
"""


def test_communities_do_not_depend_on_the_hash_seed():
    runs = {subprocess.run([sys.executable, "-c", CODE], env={**os.environ, "PYTHONHASHSEED": str(h)},
                           capture_output=True, text=True, check=True).stdout for h in (1, 2, 3)}
    assert len(runs) == 1 and len(runs.pop()) > 50
