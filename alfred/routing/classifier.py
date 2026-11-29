"""Intent classifier: maps user input to capabilities using pattern matching."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .capabilities import Capability


@dataclass(frozen=True)
class IntentPattern:
    """A pattern that maps to one or more capabilities."""
    capability: Capability
    patterns: List[str]
    weight: float = 1.0


# Intent patterns for capability classification
# Ordered by specificity (more specific patterns first)
INTENT_PATTERNS: List[IntentPattern] = [
    # Email capabilities - triage first (more specific)
    IntentPattern(
        Capability.EMAIL_TRIAGE,
        [
            r"\b(triage|sort|filter|categorize|prioritize|organize)\s+(my\s+)?(emails?|mail|inbox)\b",
            r"\bmark\s+(as\s+)?(read|unread|important|spam|archive)\b",
            r"\bdelete\s+(emails?|mail)\b",
        ],
        weight=1.3,
    ),
    IntentPattern(
        Capability.EMAIL_READ,
        [
            r"\b(read|check|fetch|get|show)\s+(my\s+)?(emails?|mail|inbox|messages?)\b",
            r"\b(any\s+)?(new|unread|latest)\s+(emails?|mail)\b",
            r"^\s*inbox\s*$",
        ],
        weight=1.2,
    ),
    IntentPattern(
        Capability.EMAIL_WRITE,
        [
            r"\b(write|compose|send|draft|reply|forward)\s+(an\s+)?(email|mail|message)\b",
            r"\bsend\s+(an\s+)?email\b",
            r"\bdraft\s+(an\s+)?email\b",
        ],
        weight=1.2,
    ),
    IntentPattern(
        Capability.EMAIL_PROCESS,
        [
            r"\b(process|handle|summarize|extract|analyze)\s+(emails?|mail|inbox)\b",
            r"\bsummarize\s+(my\s+)?(emails?|mail)\b",
            r"\bextract\s+(from\s+)?(emails?|mail)\b",
        ],
        weight=1.1,
    ),
    # Planning capabilities
    IntentPattern(
        Capability.PLANNING,
        [
            r"\b(plan|schedule|roadmap|strategy|outline)\b",
            r"\b(how\s+to|steps\s+to|approach\s+for)\b",
            r"\b(project\s+plan|weekly\s+plan|daily\s+plan)\b",
            r"\bbreak\s+down\b",
            r"\btask\s+breakdown\b",
        ],
        weight=1.1,
    ),

    # Coding capabilities
    IntentPattern(
        Capability.CODING,
        [
            r"\b(code|implement|write\s+code|function|class|module)\b",
            r"\b(python|javascript|typescript|rust|go)\b",
            r"\b(api|endpoint|database|schema)\b",
            r"\b(refactor|optimize|improve)\b",
            r"\bwrite\s+a\s+(script|function|class)\b",
        ],
        weight=1.2,
    ),

    # Debugging capabilities
    IntentPattern(
        Capability.DEBUGGING,
        [
            r"\b(debug|fix|error|bug|issue|traceback|exception)\b",
            r"\b(not\s+working|broken|fails?|crash)\b",
            r"\btroubleshoot\b",
            r"\bwhy\s+(is|does|did)\b",
        ],
        weight=1.3,
    ),

    # Image generation
    IntentPattern(
        Capability.IMAGE_GENERATION,
        [
            r"\b(generate|create|make|draw)\s+(an\s+)?(image|picture|illustration|art|logo|icon)\b",
            r"\b(image|picture|illustration|art)\s+of\b",
            r"\bdall-?e|midjourney|stable\s+diffusion\b",
        ],
        weight=1.3,
    ),

    # Video generation
    IntentPattern(
        Capability.VIDEO_GENERATION,
        [
            r"\b(generate|create|make)\s+(a\s+)?(video|clip|animation)\b",
            r"\bvideo\s+(of|from)\b",
            r"\bveo|sora|runway|pika\b",
        ],
        weight=1.3,
    ),

    # Web research
    IntentPattern(
        Capability.WEB_RESEARCH,
        [
            r"\b(search|find|look\s+up|research)\s+(the\s+)?(web|internet|online)\b",
            r"\bwhat\s+(is|are|was|were)\b",
            r"\blatest\s+(news|updates|developments)\b",
            r"\bcurrent\s+(price|status|information)\b",
            r"\bcompare\s+(products?|options?|prices?)\b",
        ],
        weight=1.1,
    ),

    # Long context
    IntentPattern(
        Capability.LONG_CONTEXT,
        [
            r"\b(summarize|digest)\s+(this|the)\s+(document|paper|report|article|book)\b",
            r"\b(long|large)\s+(document|file|context|text)\b",
            r"\bmultiple\s+(files|documents|pages)\b",
        ],
        weight=1.0,
    ),

    # Structured output
    IntentPattern(
        Capability.STRUCTURED_OUTPUT,
        [
            r"\b(json|yaml|csv|xml|table|markdown)\b",
            r"\b(structured|formatted)\s+(output|data|response)\b",
            r"\bas\s+(json|yaml|csv)\b",
            r"\bextract\s+(to|into)\s+(json|table)\b",
        ],
        weight=1.0,
    ),

    # Scheduled briefings
    IntentPattern(
        Capability.SCHEDULED_BRIEFING,
        [
            r"\b(briefing|brief|summary|digest)\s+(for|at)\s+(morning|noon|evening|night)\b",
            r"\b(daily|morning|evening)\s+(briefing|brief|summary)\b",
            r"\bschedule\s+(a\s+)?(briefing|brief)\b",
        ],
        weight=1.1,
    ),

    # Random/contextual nudges
    IntentPattern(
        Capability.RANDOM_BRIEFING,
        [
            r"\b(nudge|remind|prompt)\s+me\b",
            r"\b(contextual|random)\s+(nudge|reminder|prompt)\b",
            r"\bcheck\s+in\b",
        ],
        weight=1.0,
    ),

    # Daily digest
    IntentPattern(
        Capability.DAILY_DIGEST,
        [
            r"\b(daily|end.of.day|eod)\s+(digest|summary|recap|wrap.up)\b",
            r"\bwhat\s+(did\s+i|happened)\s+today\b",
            r"\btoday'?s\s+(summary|recap)\b",
        ],
        weight=1.1,
    ),

    # Fast chat (simple conversational)
    IntentPattern(
        Capability.FAST_CHAT,
        [
            r"^(hi|hello|hey|thanks|thank\s+you|ok|okay|sure|yeah|yep)\b",
            r"\b(how\s+are\s+you|what'?s\s+up)\b",
        ],
        weight=0.8,
    ),

    # Conversation (default fallback)
    IntentPattern(
        Capability.CONVERSATION,
        [
            r".*",
        ],
        weight=0.5,
    ),
]


def classify_intent(text: str, top_k: int = 3) -> List[Tuple[Capability, float]]:
    """
    Classify user intent into capabilities with confidence scores.

    Args:
        text: User input text
        top_k: Number of top capabilities to return

    Returns:
        List of (Capability, confidence) tuples sorted by confidence
    """
    text_lower = text.lower().strip()
    if not text_lower:
        return [(Capability.CONVERSATION, 1.0)]

    scores: Dict[Capability, float] = {}

    for pattern in INTENT_PATTERNS:
        for regex in pattern.patterns:
            if re.search(regex, text_lower, re.IGNORECASE):
                # Add weighted score
                scores[pattern.capability] = scores.get(pattern.capability, 0.0) + pattern.weight
                break  # Only count first matching pattern per capability group

    if not scores:
        return [(Capability.CONVERSATION, 1.0)]

    # Normalize scores to probabilities
    total = sum(scores.values())
    normalized = [(cap, score / total) for cap, score in scores.items()]

    # Sort by confidence descending
    normalized.sort(key=lambda x: x[1], reverse=True)

    return normalized[:top_k]


def get_primary_capability(text: str) -> Capability:
    """Get the single most likely capability for the input."""
    results = classify_intent(text, top_k=1)
    return results[0][0] if results else Capability.CONVERSATION


def is_email_related(text: str) -> bool:
    """Quick check if input is email-related."""
    email_caps = {
        Capability.EMAIL_READ,
        Capability.EMAIL_WRITE,
        Capability.EMAIL_PROCESS,
        Capability.EMAIL_TRIAGE,
    }
    results = classify_intent(text, top_k=4)
    return any(cap in email_caps for cap, _ in results)


def is_briefing_related(text: str) -> bool:
    """Quick check if input is briefing-related."""
    briefing_caps = {
        Capability.SCHEDULED_BRIEFING,
        Capability.RANDOM_BRIEFING,
        Capability.DAILY_DIGEST,
        Capability.CONTEXTUAL_NUDGE,
    }
    results = classify_intent(text, top_k=4)
    return any(cap in briefing_caps for cap, _ in results)