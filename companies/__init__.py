"""
Company registry and taxonomy.

    from companies import get_profile
    profile = get_profile("SPARC.NS")
    profile.valuation_type   # "RND_PIPELINE"

See companies/README.md for how to add or reclassify a company, and how to
record an R&D pipeline in pipelines.csv.
"""

from .taxonomy import (
    IMPLEMENTED_MODELS,
    VALUATION_TYPES,
    SUBTYPES,
    FINANCIAL_TYPES,
)
from .registry import (
    CompanyProfile,
    get_profile,
    load_registry,
    registered_tickers,
    tickers_with_valuation_type,
)
from .classifier import infer_from_vendor, data_checks
from .pipelines import load_pipelines, pipeline_for

__all__ = [
    "IMPLEMENTED_MODELS", "VALUATION_TYPES", "SUBTYPES", "FINANCIAL_TYPES",
    "CompanyProfile", "get_profile", "load_registry", "registered_tickers",
    "tickers_with_valuation_type", "infer_from_vendor", "data_checks",
    "load_pipelines", "pipeline_for",
]
