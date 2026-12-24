"""The provider kinds, once (code health step 7, E4). A new cloud provider is added here and passes every gate.

Cloud kinds cost money and send text away, so they need ``allow_cloud``, a budget and a price. The list used to be
written out in nine places, and one of them had missed OpenAI and DeepSeek.
"""

from __future__ import annotations

__all__ = ["CLOUD_KINDS", "LOCAL_KINDS", "ENGINE_KINDS", "CLOUD_SCORER_KINDS"]

CLOUD_KINDS = frozenset({"anthropic", "openai", "deepseek", "deepl", "openai_compat"})
LOCAL_KINDS = frozenset({"ollama", "ctranslate2"})

#: What a config or an engine profile may name as ``[provider] kind``.
ENGINE_KINDS = CLOUD_KINDS | LOCAL_KINDS

#: Cloud kinds that can judge a translation. DeepL only translates.
CLOUD_SCORER_KINDS = CLOUD_KINDS - {"deepl"}
