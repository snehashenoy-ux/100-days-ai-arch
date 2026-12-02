"""Day 08 · the contract between the LLM and the CSV.

Ollama forces the reply into this JSON shape. Everything else (totals,
duplicates, whether the quote is real) is checked in Python afterwards.
"""
from pydantic import BaseModel, Field

CATEGORIES = ["public", "admin", "service", "circulation", "outdoor", "residential", "other"]


class Space(BaseModel):
    name: str = Field(description="Name of the space exactly as the brief calls it, e.g. 'Multipurpose hall'")
    category: str = Field(description=f"One of: {', '.join(CATEGORIES)}")
    area_m2: float = Field(description="Area of ONE unit of this space in square metres (divide a total by the count)")
    count: int = Field(default=1, description="How many of this space the brief asks for")
    source_page: int = Field(description="Page number (the number after '=== PAGE') where this space is listed")
    quote: str = Field(description="The exact short text from the page that gives this space's area, copied character for character")


class Programme(BaseModel):
    project: str = Field(description="Name of the competition or building")
    stated_total_m2: float | None = Field(default=None, description="Total / gross floor area if the brief states one, else null")
    spaces: list[Space]
