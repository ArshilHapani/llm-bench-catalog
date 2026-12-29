"""Parse llmrequirements.com hardware pages into catalog rows.

Each /hardware/<build> page has up to 3 tables. We use two of them:

  table A  "Model | Decode tok/s | Prompt processing | Recipe | Runs"
           -> per-quant / per-context measured decode + prompt tok/s, with an
              explicit source (the 'Recipe' column). Most trustworthy for tok/s.
  table B  the big ranking table, columns include "tg/s", "pp", "TTFT @ 100K",
           "Score", ...
           -> a cleaner model name + a quant-agnostic 'Estimate' decode tok/s +
              prompt tok/s + TTFT. We use the model name + estimate, but NOT the
              per-quant cells (those are fit-flags, not tok/s).

We NEVER invent a number. A '—' or blank cell becomes has_value=0.
"""

import re
import unicodedata

import normalizer as N

_TABLE_RE = re.compile(r"<table[^>]*>.*?</table>", re.S)
_TR_RE = re.compile(r"<tr.*?</tr>", re.S)
_TD_RE = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S)
_AMP = {
    "&times;": "x", "&amp;": "&", "&rarr;": "->", "&asymp;": "~",
    "&#8776;": "~", "&#8211;": "-", "&ndash;": "-", "&#183;": "·",
    "&middot;": "·", "&nbsp;": " ",
}


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    for k, v in _AMP.items():
        text = text.replace(k, v)
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _cells(row: str) -> list:
    return [_clean(m) for m in _TD_RE.findall(row)]


def _rows(table_html: str) -> list:
    return [_cells(t) for t in _TR_RE.findall(table_html)]


def parse_model_quant_engine(cell: str):
    """'qwen3-6-35b-a3b-moe @ FP8 on vLLM (Ray TP=2)' -> (model, quant, engine)."""
    cell = cell.strip()
    if not cell:
        return None
    m = re.match(r"(.+?)\s*@\s*(.+?)(?:\s+on\s+(.+))?$", cell, re.S)
    if not m:
        return None
    model = _clean(m.group(1)).strip()
    quant = _clean(m.group(2)).strip()
    engine = _clean(m.group(3)).strip() if m.group(3) else None
    return model, quant, engine


def parse_recipe(cell: str) -> str:
    """'GitHub tonyd2wild' / 'NVIDIA Developer Forum (374523) ...' / 'Medium - X'."""
    cell = _clean(cell).strip()
    cell = re.sub(r"\bI run this\b.*$", "", cell).strip()
    cell = re.sub(r"\bBe the first to run this\b.*$", "", cell).strip()
    return cell.strip()


def _table_is(table: str, *must: str) -> bool:
    first = _cells(table) if _TR_RE.findall(table) else []
    joined = " ".join(first).lower()
    return all(h in joined for h in must)


def parse_page(html: str, device_name: str) -> list:
    """Return a list of benchmark dicts from a hardware page's tables."""
    tables = _TABLE_RE.findall(html)
    rows = []
    for t in tables:
        body = t.lower()
        # table A: per-quant / per-context measured tok/s
        if _table_is(t, "model", "decode tok/s", "prompt processing", "recipe"):
            for r in _rows(t)[1:]:
                if len(r) < 5:
                    continue
                model, quant, engine = _split(r[0])
                decode = N.to_float(r[1])
                prompt = N.to_float(r[2])
                recipe = parse_recipe(r[3])
                if not model:
                    continue
                rows.append(dict(
                    model=model, device=device_name, quant=quant,
                    metric="tokens_per_second", value=decode,
                    has_value=decode is not None, prompt_tps=prompt, ttft=None,
                    context=None, provenance="community", source=recipe or None,
                    source_name="llmrequirements",
                ))
        # table B: ranking w/ a 'tg/s' column (decode) + model name
        if "tg/s" in body and "score" in body and "model" in body:
            for r in _rows(t)[1:]:
                if len(r) < 3:
                    continue
                name = _clean_name(r[0])
                decode = N.to_float(r[1])
                prompt = N.to_float(r[2])
                ttft = N.to_float(r[3]) if len(r) > 3 else None
                if not name:
                    continue
                rows.append(dict(
                    name=name, device=device_name, quant="native",
                    metric="tokens_per_second", value=decode,
                    has_value=decode is not None, prompt_tps=prompt,
                    ttft=ttft, context=None, provenance="estimated",
                    source="https://llmrequirements.com/hardware/" + N.slugify(device_name),
                    source_name="llmrequirements",
                ))
    return rows


def _split(cell: str):
    out = parse_model_quant_engine(cell)
    if not out:
        return _clean(cell).strip(), "native", None
    model, quant, engine = out
    return model or _clean(cell).strip(), quant, engine


def _clean_name(cell: str) -> str:
    """'Qwen 3 235B-A22B (MoE) 235 B · 22 B active · moe HF' -> 'Qwen 3 235B-A22B'."""
    s = _clean(cell)
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s).strip()        # drop trailing (MoE)/(dense)
    s = re.sub(r"\s*\d+\s*B\b.*$", "", s, flags=re.I)      # drop '235 B · ... · moe HF'
    s = re.sub(r"\s+(dense|moe|diffusion-moe)\s*$", "", s, flags=re.I)
    return s.strip()