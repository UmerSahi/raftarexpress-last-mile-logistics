"""Structured Pakistani address parsing with configurable LLM provider and deterministic fallback."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.address_intelligence.normalizer import normalize_address
from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

KNOWN_LAHORE_SOCIETIES = [
    "DHA",
    "Johar Town",
    "Model Town",
    "Bahria Town",
    "Gulberg",
    "Cavalry Ground",
    "Iqbal Town",
    "Allama Iqbal Town",
    "Walled City",
    "Township",
    "Faisal Town",
    "Garden Town",
    "Shadman",
    "Cantt",
    "Sabzazar",
    "Samanabad",
    "Shahdara",
    "Valencia",
    "WAPDA Town",
    "Askari",
    "Paragon City",
    "Lake City",
    "EME Society",
]


class ParsedAddress(BaseModel):
    """Strict Pydantic schema for extracted Pakistani address components."""

    house_number: str | None = None
    street_number: str | None = None
    street_name: str | None = None
    block: str | None = None
    sector: str | None = None
    phase: str | None = None
    society: str | None = None
    area: str | None = None
    landmark: str | None = None
    city: str | None = None
    postal_code: str | None = None
    additional_instructions: str | None = None
    explicit_fields: list[str] = Field(default_factory=list)
    inferred_fields: list[str] = Field(default_factory=list)
    parser_backend: str = "deterministic"


class AddressParserProvider(ABC):
    """Abstract interface for structured address parsers."""

    @abstractmethod
    def parse(self, raw_address: str) -> ParsedAddress:
        """Parse an address string into structured components."""


class DeterministicAddressParser(AddressParserProvider):
    """Rule-based fallback parser that extracts only explicitly present components."""

    def parse(self, raw_address: str) -> ParsedAddress:
        norm = normalize_address(raw_address)
        text = norm.normalized
        if not text:
            return ParsedAddress(parser_backend="deterministic")

        explicit: list[str] = []
        inferred: list[str] = []

        house_m = re.search(r"\b(?:House|Flat|Plot|Shop|Apartment)\s+([A-Za-z0-9-]+)", text, re.IGNORECASE)
        house_number = house_m.group(1) if house_m else None
        if house_number:
            explicit.append("house_number")

        street_num_m = re.search(r"\bStreet\s+(\d+[A-Za-z]?)\b", text, re.IGNORECASE)
        street_number = street_num_m.group(1) if street_num_m else None
        if street_number:
            explicit.append("street_number")

        road_m = re.search(r"\b([A-Za-z0-9\s]+?\s+(?:Road|Boulevard|Avenue|Lane|Expressway))\b", text, re.IGNORECASE)
        street_name = road_m.group(1).strip(" ,") if road_m else None
        if street_name:
            explicit.append("street_name")

        block_m = re.search(r"\b(?:Block\s+([A-Za-z0-9-]+)|([A-Za-z0-9]+)-Block)\b", text, re.IGNORECASE)
        block = (block_m.group(1) or block_m.group(2)) if block_m else None
        if block:
            explicit.append("block")

        sector_m = re.search(r"\bSector\s+([A-Za-z0-9-]+)\b", text, re.IGNORECASE)
        sector = sector_m.group(1) if sector_m else None
        if sector:
            explicit.append("sector")

        phase_m = re.search(r"\bPhase\s+(\d+[A-Za-z]?)\b", text, re.IGNORECASE)
        phase = phase_m.group(1) if phase_m else None
        if phase:
            explicit.append("phase")

        society = None
        for soc in KNOWN_LAHORE_SOCIETIES:
            if re.search(rf"\b{re.escape(soc)}\b", text, re.IGNORECASE):
                society = soc
                explicit.append("society")
                break

        landmark_m = re.search(
            r"\b(?:near|opposite|behind|adjacent)\s+([A-Za-z0-9\s'-]+?)(?:,|$)",
            text,
            re.IGNORECASE,
        )
        landmark = landmark_m.group(1).strip(" ,") if landmark_m else None
        if landmark:
            explicit.append("landmark")

        postal_m = re.search(r"\b(54\d{3})\b", text)
        postal_code = postal_m.group(1) if postal_m else None
        if postal_code:
            explicit.append("postal_code")

        city = None
        if re.search(r"\bLahore\b", text, re.IGNORECASE):
            city = "Lahore"
            explicit.append("city")
        elif society is not None:
            city = "Lahore"
            inferred.append("city")

        return ParsedAddress(
            house_number=house_number,
            street_number=street_number,
            street_name=street_name,
            block=block,
            sector=sector,
            phase=phase,
            society=society,
            area=society,
            landmark=landmark,
            city=city,
            postal_code=postal_code,
            explicit_fields=explicit,
            inferred_fields=inferred,
            parser_backend="deterministic",
        )


class OpenAIAddressParser(AddressParserProvider):
    """Configurable LLM-based structured address parser with deterministic fallback."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        fallback: AddressParserProvider | None = None,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key or settings.llm_api_key
        self.model = model or settings.llm_model
        self.base_url = (base_url or settings.llm_base_url).rstrip("/")
        self.fallback = fallback or DeterministicAddressParser()

    def parse(self, raw_address: str) -> ParsedAddress:
        if not self.api_key:
            return self.fallback.parse(raw_address)

        system_prompt = (
            "Extract Pakistani address components as strict JSON matching: "
            "house_number, street_number, street_name, block, sector, phase, society, "
            "area, landmark, city, postal_code, additional_instructions, explicit_fields, inferred_fields. "
            "Never fabricate missing house numbers, streets, or landmarks. Return null for missing fields."
        )
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": raw_address},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.0,
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

        for attempt in range(1, 3):
            try:
                resp = httpx.post(
                    f"{self.base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                    timeout=15.0,
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                parsed_json = json.loads(content)
                parsed_json["parser_backend"] = f"llm:{self.model}"
                return ParsedAddress.model_validate(parsed_json)
            except Exception as exc:
                logger.warning("LLM address parse failed (attempt %d/2): %s", attempt, exc)

        return self.fallback.parse(raw_address)


class GeminiAddressParser(AddressParserProvider):
    """Google Gemini structured address parser with deterministic fallback."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        fallback: AddressParserProvider | None = None,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key or settings.llm_api_key
        self.model = model or settings.llm_model or "gemini-2.5-flash"
        self.fallback = fallback or DeterministicAddressParser()

    def parse(self, raw_address: str) -> ParsedAddress:
        if not self.api_key:
            return self.fallback.parse(raw_address)

        prompt = (
            "Extract Pakistani address components as strict JSON with keys: "
            "house_number, street_number, street_name, block, sector, phase, society, "
            "area, landmark, city, postal_code, additional_instructions, explicit_fields, inferred_fields. "
            "Never fabricate missing house numbers, streets, or landmarks. Return null for missing fields.\n"
            f"Address: {raw_address}"
        )
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        payload: dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }

        for attempt in range(1, 3):
            try:
                resp = httpx.post(url, json=payload, timeout=15.0)
                resp.raise_for_status()
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed_json = json.loads(text)
                parsed_json["parser_backend"] = f"gemini:{self.model}"
                return ParsedAddress.model_validate(parsed_json)
            except Exception as exc:
                logger.warning("Gemini address parse failed (attempt %d/2): %s", attempt, exc)

        return self.fallback.parse(raw_address)


def get_address_parser() -> AddressParserProvider:
    """Return configured address parser (LLM if configured, otherwise deterministic)."""
    """Return configured address parser (Gemini/OpenAI if configured, otherwise deterministic)."""
    settings = get_settings()
    if settings.llm_provider == "gemini" and settings.llm_api_key:
        return GeminiAddressParser()
    if settings.llm_provider == "openai" and settings.llm_api_key:
        return OpenAIAddressParser()
    return DeterministicAddressParser()
