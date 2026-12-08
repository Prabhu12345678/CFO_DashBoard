#!/usr/bin/env python3
"""
Multi-Model Business Term Fuzzy Matcher (all-MiniLM, bge-large, e5-large + Lexical Fuzzy).

Maps natural-language business terms (including typos like "hieght premium" or synonyms
like "combined ratio", "earned premium", "carrier") to canonical Cube.js members using
an ensemble of:
  1. all-MiniLM (Ollama `all-minilm` or SentenceTransformers `all-MiniLM-L6-v2`)
  2. bge-large  (Ollama `bge-large` or SentenceTransformers `BAAI/bge-large-en-v1.5`)
  3. e5-large   (Ollama `e5-large` or SentenceTransformers `intfloat/e5-large-v2`)
  4. Character + token fuzzy similarity (`difflib.SequenceMatcher` + n-gram cosine)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
import logging
import math
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import requests

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434").rstrip("/")

EMBEDDING_MODELS: Dict[str, str] = {
    "all-MiniLM": os.getenv("MINILM_MODEL", "all-minilm"),
    "bge-large": os.getenv("BGE_LARGE_MODEL", "bge-large"),
    "e5-large": os.getenv("E5_LARGE_MODEL", "e5-large"),
}

DEFAULT_BUSINESS_GLOSSARY: Dict[str, List[str]] = {
    "Variance.actualPremium": [
        "actual premium", "premium", "highest premium", "gross written premium", "gwp", "earned premium",
    ],
    "Variance.budgetPremium": [
        "budget premium", "budgeted premium", "budget", "planned premium", "target premium",
    ],
    "Variance.forecastPremium": [
        "forecast premium", "forecasted premium", "forecast", "projected premium",
    ],
    "Variance.budgetVarPremium": [
        "budget variance", "variance vs budget", "budget gap", "premium variance",
    ],
    "Variance.forecastVarPremium": [
        "forecast variance", "variance vs forecast", "forecast gap",
    ],
    "Variance.actualClaims": [
        "actual claims", "claims", "incurred claims", "losses", "claim cost",
    ],
    "Variance.lossRatioPct": [
        "loss ratio", "claims ratio", "lr",
    ],
    "Variance.combinedRatioPct": [
        "combined ratio", "underwriting ratio", "cr",
    ],
    "Variance.actualNetIncome": [
        "net income", "profit", "net profit", "bottom line", "earnings",
    ],
    "Customer.customerName": [
        "customer", "customers", "client", "clients", "account", "policyholder", "insured",
    ],
    "Customer.customerSegment": [
        "customer segment", "segment", "tier", "enterprise", "corporate", "individual",
    ],
    "Country.countryName": [
        "country", "countries", "nation", "geography", "market",
    ],
    "Country.region": [
        "region", "regions", "territory", "emea", "apac", "north america",
    ],
    "BusinessLine.businessLineName": [
        "business line", "line of business", "lob", "division",
    ],
    "Product.productName": [
        "product", "products", "coverage", "plan",
    ],
    "Channel.channelName": [
        "channel", "distribution channel", "broker", "agent", "direct",
    ],
    "Time.fiscalYear": [
        "fiscal year", "year", "fy", "annual",
    ],
    "Time.fiscalQuarter": [
        "fiscal quarter", "quarter", "q1", "q2", "q3", "q4",
    ],
    "BalanceSheet.solvencyRatio": [
        "solvency", "insolvency", "in solvency", "solvency ratio", "capital adequacy",
    ],
    "BalanceSheet.requiredSolvencyCapital": [
        "required solvency capital", "solvency capital", "scr",
    ],
    "BalanceSheet.shareholdersEquity": [
        "shareholders equity", "equity", "net worth",
    ],
    "BalanceSheet.totalAssets": [
        "total assets", "assets", "balance sheet assets",
    ],
    "BalanceSheet.totalLiabilities": [
        "total liabilities", "liabilities",
    ],
    "BalanceSheet.claimsReserves": [
        "claims reserves", "reserves", "loss reserves",
    ],
    "BalanceSheet.reserveLeverageRatio": [
        "reserve leverage", "reserve leverage ratio",
    ],
    "Reinsurance.treatyType": [
        "treaty", "treaty type", "reinsurance treaty", "quota share", "excess of loss",
    ],
    "Reinsurance.reinsurerName": [
        "reinsurer", "reinsurers", "reinsurance",
    ],
    "Entity.entityName": [
        "entity", "entities", "legal entity",
    ],
    "AccountManager.managerName": [
        "account manager", "account managers", "manager",
    ],
}


@dataclass
class TermMatch:
    member: str
    matched_phrase: str
    ensemble_score: float
    model_scores: Dict[str, float] = field(default_factory=dict)


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _char_trigram_vec(text: str) -> Dict[str, float]:
    s = f"  {re.sub(r'[^a-z0-9 ]+', ' ', text.lower()).strip()}  "
    counts: Dict[str, float] = {}
    for i in range(max(0, len(s) - 2)):
        tri = s[i : i + 3]
        counts[tri] = counts.get(tri, 0.0) + 1.0
    return counts


def _sparse_cosine(a: Dict[str, float], b: Dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b[k] for k, v in a.items() if k in b)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _lexical_fuzzy_score(query: str, candidate: str) -> float:
    """Combined token-level + character-trigram fuzzy similarity in [0, 1]."""
    q_clean = re.sub(r"[^a-z0-9 ]+", " ", query.lower()).strip()
    c_clean = re.sub(r"[^a-z0-9 ]+", " ", candidate.lower()).strip()
    if not q_clean or not c_clean:
        return 0.0

    q_tokens = q_clean.split()
    c_tokens = c_clean.split()

    # Best fuzzy token match for each candidate token against any query token
    token_scores: List[float] = []
    for ct in c_tokens:
        best = max((SequenceMatcher(None, ct, qt).ratio() for qt in q_tokens), default=0.0)
        token_scores.append(best)
    avg_token_sim = sum(token_scores) / max(1, len(token_scores))

    # Sub-phrase sequence ratio
    seq_sim = SequenceMatcher(None, c_clean, q_clean).ratio()
    tri_sim = _sparse_cosine(_char_trigram_vec(q_clean), _char_trigram_vec(c_clean))
    return round(0.55 * avg_token_sim + 0.25 * tri_sim + 0.20 * seq_sim, 4)


class BusinessTermMatcher:
    """
    Ensemble fuzzy + dense-embedding matcher across all-MiniLM, bge-large, and e5-large.
    """

    def __init__(
        self,
        ollama_base_url: Optional[str] = None,
        models: Optional[Dict[str, str]] = None,
        enable_remote_embeddings: bool = True,
        timeout_seconds: float = 2.0,
    ) -> None:
        self.ollama_base_url = (ollama_base_url or DEFAULT_OLLAMA_BASE_URL).rstrip("/")
        self.models = dict(models or EMBEDDING_MODELS)
        self.enable_remote_embeddings = enable_remote_embeddings
        self.timeout_seconds = timeout_seconds

        # member -> list of business phrases
        self._glossary: Dict[str, List[str]] = {
            k: list(v) for k, v in DEFAULT_BUSINESS_GLOSSARY.items()
        }
        # (model_label, text) -> vector
        self._embed_cache: Dict[Tuple[str, str], List[float]] = {}
        self._unavailable_models: set[str] = set()

    def register_cubes(self, cubes: List[Dict[str, Any]]) -> None:
        """Index measure and dimension names/titles from Cube.js metadata."""
        for cube in cubes:
            for section in ("measures", "dimensions", "timeDimensions"):
                for item in cube.get(section) or []:
                    member = str(item.get("name", "")).strip()
                    if not member:
                        continue
                    phrases = self._glossary.setdefault(member, [])
                    leaf = member.split(".")[-1]
                    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", leaf).lower()
                    for cand in (spaced, str(item.get("title", "")).lower().strip()):
                        if cand and cand not in phrases:
                            phrases.append(cand)

    def _embed(self, model_label: str, text: str) -> List[float]:
        cache_key = (model_label, text)
        if cache_key in self._embed_cache:
            return self._embed_cache[cache_key]
        if not self.enable_remote_embeddings or model_label in self._unavailable_models:
            return []

        model_name = self.models.get(model_label, model_label)
        prompt_text = f"query: {text}" if "e5" in model_label.lower() else text
        try:
            resp = requests.post(
                f"{self.ollama_base_url}/api/embeddings",
                json={"model": model_name, "prompt": prompt_text},
                timeout=self.timeout_seconds,
            )
            if resp.status_code == 404:
                self._unavailable_models.add(model_label)
                return []
            resp.raise_for_status()
            vec = resp.json().get("embedding")
            if isinstance(vec, list) and vec:
                fvec = [float(x) for x in vec]
                self._embed_cache[cache_key] = fvec
                return fvec
        except Exception:
            self._unavailable_models.add(model_label)
        return []

    def match(
        self, prompt: str, top_k: int = 5, min_score: float = 0.45, use_embeddings: bool = True,
    ) -> List[TermMatch]:
        """
        Match natural-language business terms in `prompt` against Cube.js members
        using all-MiniLM, bge-large, e5-large, and lexical fuzzy scoring.
        """
        prompt_vecs: Dict[str, List[float]] = (
            {label: self._embed(label, prompt) for label in self.models}
            if use_embeddings else {}
        )

        best_per_member: Dict[str, TermMatch] = {}
        for member, phrases in self._glossary.items():
            for phrase in phrases:
                fuzzy = _lexical_fuzzy_score(prompt, phrase)
                model_scores: Dict[str, float] = {"fuzzy": fuzzy}
                dense_vals: List[float] = []

                for label, pvec in prompt_vecs.items():
                    if pvec:
                        cvec = self._embed(label, phrase)
                        sim = max(0.0, _cosine(pvec, cvec)) if cvec else fuzzy
                    else:
                        sim = fuzzy
                    model_scores[label] = round(sim, 4)
                    dense_vals.append(sim)

                ensemble = round(
                    0.45 * fuzzy + 0.55 * (sum(dense_vals) / len(dense_vals)) if dense_vals else fuzzy,
                    4,
                )
                prev = best_per_member.get(member)
                if prev is None or ensemble > prev.ensemble_score:
                    best_per_member[member] = TermMatch(
                        member=member,
                        matched_phrase=phrase,
                        ensemble_score=ensemble,
                        model_scores=model_scores,
                    )

        ranked = sorted(best_per_member.values(), key=lambda m: m.ensemble_score, reverse=True)
        return [m for m in ranked if m.ensemble_score >= min_score][:top_k]
