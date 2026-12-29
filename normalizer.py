"""Normalisation helpers: turn messy source strings into clean catalog values.

The guiding principle: never invent a number. A cell that is blank, a dash, or
non-numeric is represented as ``has_value=0`` (referenced but not measured),
never as a fabricated tok/s.
"""

import re
import unicodedata

import config

# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


def to_float(text):
    """Return a float from a string, or None if there is no clean number.

    '1,450 pp' -> 1450.0 ; '24 t/s' -> 24.0 ; '45.5 @ 1000K' -> 45.5 ;
    '—' / '' / 'N/A' -> None.
    """
    if text is None:
        return None
    s = unicodedata.normalize("NFKC", str(text)).replace("\u2212", "-")
    s = s.replace(",", "").replace(" ", "")
    m = _NUMBER_RE.search(s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def parse_context(token):
    """'1000K' / '128K' / '2.5M' / '26K' -> integer context length."""
    if token is None:
        return None
    s = unicodedata.normalize("NFKC", str(token)).replace(",", "").replace(" ", "").upper()
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*([KM]?)", s)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2)
    if unit == "M":
        val *= 1_000_000
    elif unit == "K":
        val *= 1_000
    return int(val)


# ---------------------------------------------------------------------------
# Quant
# ---------------------------------------------------------------------------
def normalize_quant(text):
    if not text:
        return "native"
    s = unicodedata.normalize("NFKC", str(text)).strip()
    s = re.sub(r"\s+", " ", s)
    key = s.lower()
    if key in config.QUANT_CANONICAL:
        return config.QUANT_CANONICAL[key]
    # llmcheck style: strip trailing spaces; keep as-is but upper-cased
    return s


# ---------------------------------------------------------------------------
# Family / params / kind
# ---------------------------------------------------------------------------
def infer_family(model_name: str) -> str:
    if not model_name:
        return "Other"
    s = unicodedata.normalize("NFKC", model_name).strip()
    # longest-prefix-first (config lists roughly longest first but be safe)
    for prefix in sorted(config.FAMILY_PREFIXES, key=len, reverse=True):
        if s.lower().startswith(prefix.lower()):
            return prefix
    return "Other"


def parse_params(model_name: str) -> str:
    """Best-effort parameter count label, e.g. '30B', '30B-A3B', '753B-A18B'."""
    if not model_name:
        return None
    s = unicodedata.normalize("NFKC", model_name)
    s = re.sub(r"\s+", " ", s)
    # strip trailing provider / size annotations like '235 B · 22 B active · moe HF'
    s = re.split(r"[·|]", s)[0].strip()
    m = re.search(r"(\d+(?:\.\d+)?)\s*B(?:\s*[-–]?\s*(\d+(?:\.\d+)?)\s*B)?", s, re.I)
    if m:
        base = m.group(1).rstrip("0") or m.group(1)
        if m.group(2):
            active = m.group(2).rstrip("0") or m.group(2)
            return f"{base}B-A{active}B"
        return f"{base}B"
    return None


def parse_kind(model_name: str) -> str:
    s = unicodedata.normalize("NFKC", model_name).lower()
    if "closed" in s or "google ·" in s or "openai ·" in s or "anthropic ·" in s:
        return "closed"
    if "diffusion" in s:
        return "diffusion-moe"
    if "moe" in s or re.search(r"-\s*\d+b", s):
        return "moe"
    if "dense" in s:
        return "dense"
    return "dense"


def slugify(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "n-a"


# ---------------------------------------------------------------------------
# Device
# ---------------------------------------------------------------------------
def device_kind(cpu_or_name: str) -> str:
    s = str(cpu_or_name or "").lower()
    if "spark" in s or "gb10" in s or "h100" in s or "h200" in s or "b200" in s \
            or "rtx" in s or "arc" in s or "mi3" in s or "mi5" in s or "w7" in s \
            or "r97" in s or "ascent" in s or "halo" in s:
        return "gpu"
    if any(x in s for x in ("m1", "m2", "m3", "m4", "m5", "m6", "mac", "mbp", "mba")):
        return "apple"
    return "gpu"