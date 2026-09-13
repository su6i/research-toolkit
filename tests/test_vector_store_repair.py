"""
Regression test for VectorStore's pre-0.6 chromadb config self-repair.

Reproduces the exact on-disk shape chromadb <0.6 left behind
(collections.config_json_str = '{}'), which chromadb 0.6.3 fails to open with a
bare KeyError. Uses a throwaway tmp_path — never touches the real data/vectors
store.
"""
import os
import sqlite3

import chromadb
from chromadb.config import Settings

from src.modules.idea_generator.storage.vector_store import VectorStore


def test_self_repair_preserves_real_hnsw_space(tmp_path):
    persist_dir = str(tmp_path / "vectors")

    # Create a collection the way an OLD store might have: a non-default HNSW
    # space ("ip"), so a naive repair that always assumes cosine would corrupt
    # the index instead of fixing it.
    client = chromadb.PersistentClient(
        path=persist_dir, settings=Settings(anonymized_telemetry=False)
    )
    client.get_or_create_collection(name="ideas", metadata={"hnsw:space": "ip"})
    del client

    db_path = os.path.join(persist_dir, "chroma.sqlite3")
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE collections SET config_json_str = '{}' WHERE name = 'ideas'")
    conn.commit()
    conn.close()

    # Sanity: this reproduces the crash chromadb 0.6.3 raises on a pre-0.6 store.
    import pytest
    with pytest.raises((KeyError, ValueError)):
        chromadb.PersistentClient(
            path=persist_dir, settings=Settings(anonymized_telemetry=False)
        ).get_or_create_collection(name="ideas")

    # VectorStore must self-repair and come up with a usable collection.
    vs = VectorStore(persist_dir)
    assert vs._col.count() == 0

    # A backup of the pre-repair file must exist.
    backups = [f for f in os.listdir(persist_dir) if f.startswith("chroma.sqlite3.bak-")]
    assert backups, "expected a pre-repair backup file"

    # The real space ("ip") must be preserved, not silently replaced with cosine.
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT config_json_str FROM collections WHERE name = 'ideas'")
    config_json_str = cur.fetchone()[0]
    conn.close()
    assert '"space": "ip"' in config_json_str
    assert '"_type": "CollectionConfigurationInternal"' in config_json_str
