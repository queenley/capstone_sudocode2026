"""The knowledge base. ``docs/design.md`` section 7.

- :mod:`.corpus`: the chunks: the organisers' policy sections and the team's
  approved FAQ and playbook entries, each with its validity window, its
  restriction, its industry and the changelog entries that explain it;
- :mod:`.lexical`: BM25 over syllables and syllable pairs, with and without
  accents;
- :mod:`.semantic`: the local embedding model (ONNX on CPU) and the passage
  vectors, cached on disk;
- :mod:`.search`: hybrid retrieval by Reciprocal Rank Fusion, the version in
  force on the day that matters, and when to abstain.

:func:`build` puts them together as ``config/knowledge.yaml`` says. The
knowledge server builds its index with it, and so does the evaluation's
``rag`` command, so what is measured is what answers calls.
"""

from __future__ import annotations

import json
from typing import Any, Sequence

from ...config.config_manager import btc_data_dir, embedding_dir, get_knowledge_config, kb_dir
from . import corpus, expand, semantic
from .search import KnowledgeBase, Settings


def promotions() -> list[dict[str, Any]]:
    """The organisers' promotions: what a campaign's entry takes its days and products from."""
    data = json.loads((btc_data_dir() / "catalog" / "promotions.json").read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data["promotions"]


def _categories() -> dict[str, str]:
    """Each SKU's category, its variants' too."""
    data = json.loads((btc_data_dir() / "catalog" / "products.json").read_text(encoding="utf-8"))
    products = data if isinstance(data, list) else data["products"]
    return {sku: product["category"] for product in products
            for sku in (product["sku"], *(variant["variant_sku"] for variant in product.get("variants") or ()))}


def _names() -> list[str]:
    """The catalogue's product and variant names: words a customer asks with that the policies may never write."""
    data = json.loads((btc_data_dir() / "catalog" / "products.json").read_text(encoding="utf-8"))
    products = data if isinstance(data, list) else data["products"]
    return [name for product in products
            for name in (product.get("name"), *(variant.get("name") for variant in product.get("variants") or ()))
            if name]


def build(entries: Sequence[corpus.Chunk] | None = None, *, embed: bool = True) -> KnowledgeBase:
    """The organisers' corpus plus *entries*, indexed.

    *entries* are the team's approved ones; None reads them from the
    configured version file (the server passes the rows of ``kb_chunks``
    instead, which also hold the demo entries). ``embed=False`` builds the
    keyword-only index, the fallback when no model can be loaded.
    """
    config = get_knowledge_config()
    team = list(entries) if entries is not None else corpus.load_version(kb_dir(), config.version)
    chunks = expand.attach(corpus.policy_chunks(btc_data_dir() / "policy")) + corpus.with_campaigns(team, promotions())
    r = config.retrieval
    settings = Settings(top_k=r.top_k, fusion_k=r.fusion_k, k1=r.k1, b=r.b, accents=r.accents,
                        abstain_cosine=r.abstain_cosine, abstain_coverage=r.abstain_coverage)
    embedder, cache = None, None
    if embed and config.embedding is not None:
        directory = embedding_dir() / config.embedding.name
        embedder = semantic.ensure(config.embedding.repo, directory, model_file=config.embedding.model_file,
                                   threads=config.embedding.threads)
        cache = directory / "vectors.npz"
    return KnowledgeBase(chunks, settings=settings, embedder=embedder, cache=cache, categories=_categories(),
                         vocabulary=_names())
