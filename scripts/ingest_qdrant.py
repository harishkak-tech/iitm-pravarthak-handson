"""Ingest the searchable PDF policy corpus into Qdrant.

Examples:
    python scripts/ingest_qdrant.py
    python scripts/ingest_qdrant.py --collection policy_corpus_v2
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.pipeline import index_corpus_in_qdrant, qdrant_log_context
from src.pipeline.logging_config import get_logger
from src.settings_store import load_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Chunk, embed, and persist the corpus in Qdrant.")
    parser.add_argument("--corpus-dir", type=Path, default=None, help="Override rag.corpus.directory")
    parser.add_argument("--collection", default=None)
    parser.add_argument("--catalogue-db", type=Path, help="Scheme metadata database (default data/m3_catalogue.db)")
    args = parser.parse_args()
    rag_settings = load_settings().rag
    if args.corpus_dir:
        rag_settings = rag_settings.model_copy(deep=True)
        rag_settings.corpus.directory = args.corpus_dir
    collection_name = args.collection or rag_settings.collection_name()
    destination = f"{qdrant_log_context(rag_settings)} collection={collection_name}"
    get_logger().info(destination)
    print(destination, flush=True)

    count, version = index_corpus_in_qdrant(
        rag_settings.corpus.directory,
        return_version=True,
        collection_name=collection_name,
        rag_settings=rag_settings,
        catalogue_db=args.catalogue_db,
    )
    print(f"Stored {count} chunks in Qdrant collection '{collection_name}'.")
    print("Published scheme metadata to", args.catalogue_db or ROOT / "data/m3_catalogue.db")
    if rag_settings.qdrant.versioned_ingestion_enabled:
        print(f"Published knowledge-base version: {version}")
    else:
        print("Unversioned mode: this collection retains only the current ingestion.")


if __name__ == "__main__":
    main()

