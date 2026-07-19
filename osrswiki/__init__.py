"""osrswiki — a clean, LLM-friendly client for the Old School RuneScape wiki.

Public API::

    from osrswiki import Wiki

    wiki = Wiki()
    info = wiki.page_info("Dragon scimitar")     # discovery
    text = wiki.extract("Dragon scimitar")        # intro plain text
    item = wiki.item("Dragon scimitar")           # Infobox Item (wikitext)
    data = wiki.item_data("Abyssal whip")         # typed item data (bucket)
    q    = wiki.quest("Animal Magnetism")         # requirements + rewards
    m    = wiki.monster("Abyssal demon")          # Infobox Monster
    drops = wiki.drops("Abyssal demon")           # bucket: per-version rows
    srcs = wiki.drop_sources("Shield left half")  # bucket: incl. RDT sources
    tables = wiki.tables("Mahogany Homes")        # parsed HTML tables

    # Raw Bucket access (structured data, one call, no parsing):
    rows = (wiki.bucket_query("dropsline")
              .where("item_name", "Abyssal whip")
              .select("page_name", "drop_json")
              .run())
"""

from .bucket import BUCKET_SCHEMAS, BucketClient, BucketQuery, Or, schema
from .client import (
    DEFAULT_CACHE_TTL,
    ApiClient,
    ApiError,
    PageNotFound,
    WikiError,
)
from .tables import (
    Cell,
    Table,
    filter_tables,
    parse_references,
    parse_tables,
    resolve_ref_ids,
)
from .wikitext import clean_value, parse_template, find_template
from .extractors import (
    DropEntry,
    DropSource,
    Requirement,
    Reward,
    drop_entry_from_bucket_row,
    drop_source_from_bucket_row,
    parse_infobox,
    parse_quest,
    parse_monster,
    parse_item,
    parse_bonuses,
    extract_drops_from_table,
    extract_drop_sources,
    parse_drops_wikitext,
    parse_rarity,
    parse_quantity,
)
from .wiki import Wiki, PageInfo, SectionInfo

__all__ = [
    "Wiki",
    "PageInfo",
    "SectionInfo",
    "ApiClient",
    "WikiError",
    "PageNotFound",
    "ApiError",
    "DEFAULT_CACHE_TTL",
    "Table",
    "Cell",
    "parse_tables",
    "filter_tables",
    "parse_references",
    "resolve_ref_ids",
    "clean_value",
    "parse_template",
    "find_template",
    "DropEntry",
    "DropSource",
    "Requirement",
    "Reward",
    "drop_entry_from_bucket_row",
    "drop_source_from_bucket_row",
    "parse_infobox",
    "parse_quest",
    "parse_monster",
    "parse_item",
    "parse_bonuses",
    "extract_drops_from_table",
    "extract_drop_sources",
    "parse_drops_wikitext",
    "parse_rarity",
    "parse_quantity",
    "BucketClient",
    "BucketQuery",
    "BUCKET_SCHEMAS",
    "Or",
    "schema",
]

__version__ = "2.0.0"
