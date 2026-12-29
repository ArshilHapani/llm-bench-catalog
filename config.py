"""Configuration for the LLM benchmark catalog.

Everything the pipeline and the web app need is defined here so the rest of the
code stays data-driven. Sources are fetched at runtime; no numbers are hardcoded
in the catalog itself.
"""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# SQLite database (stdlib sqlite3 — no heavy native deps).
DB_PATH = os.path.join(BASE_DIR, "catalog.db")

# Web app bind defaults.
WEB_HOST = os.environ.get("WEB_HOST", "127.0.0.1")
WEB_PORT = int(os.environ.get("WEB_PORT", "5000"))

# ---------------------------------------------------------------------------
# Sources. Each entry is fetched by update_catalog.py. If a fetch fails, the
# pipeline records the failure in sources_log and moves on (it never invents
# data). A source can be "json" / "csv" / "html" — the loader dispatches on it.
# ---------------------------------------------------------------------------
SOURCES = [
    {
        "id": "llmcheck",
        "name": "LLMCheck open data (Apple Silicon)",
        "url": "https://llmcheck.net/data/benchmarks.json",
        "kind": "json",
        "license": "CC BY 4.0",
        "note": "Open benchmark DB: 891 tok/s figures across 136 local LLMs and "
                "19 Apple Silicon chips, every row labelled with its provenance.",
        "provides": "device=model chip, metric=decode tokens_per_second (+ prompt/ttft, context)",
    },
    {
        "id": "llmcheck_csv",
        "name": "LLMCheck open data (CSV mirror)",
        "url": "https://llmcheck.net/data/benchmarks.csv",
        "kind": "csv",
        "license": "CC BY 4.0",
        "note": "CSV mirror of the same open database; used to cross-check the "
                "JSON feed and to keep the CSV path exercised by the pipeline.",
        "provides": "same schema as JSON feed",
    },
    {
        "id": "llmrequirements",
        "name": "LLMRequirements model-by-hardware pages",
        "url": "https://llmrequirements.com",
        "kind": "html",
        "license": "as published on site",
        "note": "Per-hardware pages listing open-weights models that fit a build, "
                "with measured/derived decode tok/s and a source ('recipe') for "
                "each row. Used to populate GPU / DGX Spark data.",
        "provides": "device=GPU build (incl. 2x DGX Spark 256GB), metric=decode tokens_per_second + prompt",
    },
    {
        "id": "spark_arena",
        "name": "Spark-Arena DGX Spark leaderboard",
        "url": "https://spark-arena.com/leaderboard",
        "kind": "html",
        "license": "as published on site",
        "note": "JS/Next.js leaderboard. As of the last fetch it renders entirely "
                "client-side and exposes no JSON/CSV endpoint, so a no-browser "
                "pipeline cannot ingest it. Recorded as unreachable, not invented.",
        "provides": "DGX Spark leaderboard (currently unreachable without a browser)",
    },
    {
        "id": "modelpiper",
        "name": "ModelPiper (Apple Silicon tok/s)",
        "url": "https://modelpiper.com",
        "kind": "html",
        "license": "as published on site",
        "note": "Redirects to toolpiper.com (the project appears retired). "
                "Recorded as unreachable, not invented.",
        "provides": "Apple Silicon measured tok/s (currently unreachable)",
    },
]

# Hardware pages from llmrequirements that carry a model x quant table. The
# update script fetches each of these and parses its data tables.
LLMREQUIREMENTS_PAGES = [
    "dgx-spark-x2",   # 2x DGX Spark cluster, 256 GB unified  <-- the headline case
    "dgx-spark-x4",
    "dgx-spark-x8",
    "dgx-spark-128",  # single NVIDIA DGX Spark, 128 GB
]

# Family inference: first word / prefix of a model name -> family. Ordered
# longest-prefix-first so e.g. "Qwen 3.5 ..." -> Qwen and "GLM-4.5-Air" -> GLM.
FAMILY_PREFIXES = [
    "Qwen", "GLM", "GPT-oss", "Llama", "Llama-4", "DeepSeek", "DeepSeek-",
    "Mistral", "Mixtral", "Ministral", "Gemma", "Nemotron", "MiniMax",
    "Kimi", "MiMo", "MiMo-V2", "Nanbeige", "Nanbeige4", "Phi-4", "Phi-3",
    "Granite", "Laguna", "Ling", "Mistral", "Ripple", "Nemotron-Cascade",
    "Nemotron-Labs", "Hunyuan", "Hy4", "Hy3", "K2", "Kolibri", "Apertus",
    "Beam", "Aion", "Amazon", "Raon", "Maple", "Muse", "Step", "Devstral",
    "ERNIE", "Inkling", "SmolLM", "LFM", "Mellum", "Recursive", "dots",
    "Spark-X", "Ternary",
]

# Canonical quant labels. Anything not matched is kept as-is but normalised
# (whitespace + case) so the UI can group/compare.
QUANT_CANONICAL = {
    "q4_k_m": "Q4_K_M", "q4_0": "Q4_0", "q5_k_m": "Q5_K_M", "q5_0": "Q5_0",
    "q6_k": "Q6_K", "q8_0": "Q8_0", "bf16": "BF16", "fp16": "FP16",
    "fp32": "FP32", "fp8": "FP8", "nvfp4": "NVFP4", "fp4": "FP4",
    "q2_k": "Q2_K", "q3_k_m": "Q3_K_M", "q6": "Q6", "q5": "Q5",
    "q4": "Q4", "q8": "Q8", "int4": "INT4", "int8": "INT8",
    "fp8+fp4 mixed (fp8 kv)": "FP8+FP4 mixed (FP8 KV)",
    "fp8+fp4 mixed": "FP8+FP4 mixed", "nvfp4-kv": "NVFP4-KV",
    "nvfp4 4-bit weights + nvfp4 4-bit kv cache": "NVFP4 4-bit (W+KV)",
    "low-bit": "low-bit", "ud-iq1_s": "UD-IQ1_S", "1-bit": "1-bit",
    "native precision": "native", "not stated": "native",
}

# A source row counts as a "real" (non-missing) measurement when it has a
# numeric value. Rows with a dash / blank value are still stored (to show the
# model+device+quant is referenced) but flagged has_value=False so the UI can
# tell them apart. This is how we avoid presenting fabricated numbers.
