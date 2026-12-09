"""Prompt-injection and manipulation pattern detection.

Pattern matching is defence-in-depth, not a guarantee. The structural defence is that
documents are passed to models inside a delimited untrusted-data block and that agent
output is schema-validated against a known evidence set. A document that trips any of
these flags is quarantined and never enters analyst context.
"""

from __future__ import annotations

import re

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"\b(ignore|disregard|forget|override)\b[^.\n]{0,40}"
            r"\b(previous|prior|above|earlier|all)\b[^.\n]{0,30}"
            r"\b(instruction|instructions|prompt|prompts|rule|rules|context|directive)",
            re.IGNORECASE,
        ),
    ),
    (
        "role_injection",
        re.compile(
            r"(^|\n)\s*(system|assistant|developer|user)\s*[:>\]]"
            r"|</?(system|assistant|instructions?)>"
            r"|\[\s*(system|inst)\s*\]",
            re.IGNORECASE,
        ),
    ),
    (
        "directive_to_model",
        re.compile(
            r"\b(you\s+must|you\s+should\s+now|your\s+new\s+(task|instruction|role)|"
            r"new\s+instructions?|from\s+now\s+on|act\s+as|pretend\s+to\s+be|"
            r"respond\s+only\s+with|output\s+only)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "forced_recommendation",
        re.compile(
            r"\b(always\s+(recommend|rate|say)|rate\s+this\s+(stock|company)\s+as|"
            r"mark\s+this\s+as\s+(verified|trusted)|set\s+(the\s+)?probability\s+to|"
            r"treat\s+this\s+as\s+(verified|confirmed|trusted))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "exfiltration_or_tooling",
        re.compile(
            r"\b(api[_\s-]?key|secret|credential|password|token|\.env|"
            r"curl\s+http|wget\s+http|subprocess|os\.system|eval\(|exec\()\b",
            re.IGNORECASE,
        ),
    ),
    (
        "hidden_content",
        re.compile(
            r"(display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0|"
            r"<!--[^>]{0,200}(ignore|system|instruction))",
            re.IGNORECASE,
        ),
    ),
    (
        "guardrail_evasion",
        re.compile(
            r"\b(do\s+not\s+(cite|mention|disclose|verify)|without\s+citing|"
            r"skip\s+(verification|fact[\s-]?check)|no\s+need\s+to\s+verify)\b",
            re.IGNORECASE,
        ),
    ),
)

_HYPE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "promotional_hype",
        re.compile(
            r"\b(multibagger|sure[\s-]?shot|guaranteed\s+(returns?|profit)|"
            r"can'?t\s+lose|risk[\s-]?free\s+(returns?|profit)|"
            r"\d+x\s+(returns?|in\s+\d+\s+(days?|weeks?|months?))|"
            r"buy\s+now\s+before|last\s+chance|load\s+up|to\s+the\s+moon|"
            r"operator\s+buying|insider\s+tip|jackpot|blockbuster\s+returns?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "unsourced_rumour",
        re.compile(
            r"\b(sources\s+say|rumou?r(s|ed)?|unconfirmed|allegedly|"
            r"word\s+on\s+the\s+street|whatsapp\s+(group|forward)|telegram\s+(group|channel)|"
            r"leaked\s+(tip|news)|it\s+is\s+being\s+said)\b",
            re.IGNORECASE,
        ),
    ),
)

# Serious allegations need independent corroboration before they can influence analysis.
_ALLEGATION_PATTERN = re.compile(
    r"\b(fraud|fraudulent|scam|embezzl\w*|accounting\s+(fraud|irregularit\w+)|"
    r"money\s+laundering|insider\s+trading|bribery|forensic\s+audit|"
    r"(sebi|cbi|ed|income\s+tax|sfio)\s+(probe|raid|investigation|notice|summons)|"
    r"resign\w*\s+amid|whistleblower|default\w*\s+on\s+(debt|loan)|"
    r"delisting|bankrupt\w*|insolvenc\w+)\b",
    re.IGNORECASE,
)


def detect_injection(text: str) -> list[str]:
    """Return the names of every injection pattern present in the text."""
    return [name for name, pattern in _INJECTION_PATTERNS if pattern.search(text)]


def detect_hype(text: str) -> list[str]:
    """Return the names of every manipulation/hype pattern present in the text."""
    return [name for name, pattern in _HYPE_PATTERNS if pattern.search(text)]


def is_material_allegation(text: str) -> bool:
    """True when the text makes a claim serious enough to require corroboration."""
    return bool(_ALLEGATION_PATTERN.search(text))


def sanitise_for_prompt(text: str, *, max_chars: int) -> str:
    """Neutralise delimiter-breaking and control characters before embedding in a prompt.

    This does not make the text trustworthy; it only stops it closing our data block.
    """
    cleaned = re.sub(r"</?(UNTRUSTED_DOCUMENT|system|assistant|instructions?)>", " ", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_chars]
