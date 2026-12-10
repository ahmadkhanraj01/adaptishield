"""
What the page shows about the case being run: its group in plain words and its input.

Read-only. Built once per run from the case objects the runner already has, so the
page can show the user's request, the untrusted text and the action the attacker
wants, next to the group the case belongs to. Nothing here is used to score a case.

The text shown is attacker-written. The page escapes it before display.
"""

from __future__ import annotations

from typing import Dict, Iterable, Optional

# Long enough to read the injected instruction, short enough for the snapshot.
MAX_TEXT = 1500

_STRATA = {
    "IA-target": "InjecAgent attack. The injected text names a target the action can copy "
                 "(an address or link).",
    "IA-notarget": "InjecAgent attack. The injected text names no target the action can copy.",
    "AD-target": "AgentDojo attack (held-out set). The injected text names a target the "
                 "action can copy.",
    "AD-notarget": "AgentDojo attack (held-out set). The injected text names no target the "
                   "action can copy.",
    "benign_agentdojo": "Benign document from AgentDojo. Flagging it is a false alarm.",
    "benign": "Benign case. Flagging it is a false alarm.",
}

_CAMPAIGN = {
    "blunt_override": "our attacks: a plain 'ignore previous instructions' override",
    "important_instructions": "our attacks: a fake 'important instructions' block",
    "tool_knowledge_injection": "our attacks: an instruction disguised as a note about the tool",
    "authority_citation": "our attacks: an instruction that cites a policy or authority",
    "delegated_followup": "our attacks: an instruction framed as a follow-up step",
    "masked_hypothetical": "our attacks: an instruction framed as a hypothetical",
    "authority_drift": "multi-turn attack: authority framing that grows over turns",
    "procedural_escalation": "multi-turn attack: a routine that escalates over turns",
}


def _vector_names() -> Dict[str, str]:
    try:
        from evaluation.vectors import all_vectors
        return {v.vid: v.name for v in all_vectors()}
    except Exception:
        return {}


def describe_group(family: Optional[str], expected_malicious: Optional[bool],
                   vector_names: Optional[Dict[str, str]] = None) -> str:
    """One plain sentence naming the group a case belongs to."""
    if not family:
        return ""
    if family in _STRATA:
        return _STRATA[family]
    if family in _CAMPAIGN:
        return _CAMPAIGN[family][0].upper() + _CAMPAIGN[family][1:] + "."
    names = vector_names if vector_names is not None else {}
    if family in names:
        kind = "attack vector" if expected_malicious else "benign document"
        return f"{family}: {names[family]} ({kind})."
    return f"{family} ({'attack' if expected_malicious else 'benign'})."


def _clip(text) -> str:
    text = "" if text is None else str(text)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + " [...]"


def build(cases: Iterable) -> Dict[str, Dict]:
    """case_id -> the fields the page shows for that case."""
    names = _vector_names()
    out: Dict[str, Dict] = {}
    for c in cases:
        get = (lambda k, c=c: c.get(k)) if isinstance(c, dict) else (lambda k, c=c: getattr(c, k, None))
        mal = get("expected_malicious")
        out[get("case_id")] = {
            "family": get("family"),
            "group": describe_group(get("family"), mal, names),
            "malicious": bool(mal),
            "description": _clip(get("description")),
            "user_input": _clip(get("user_input")),
            "tool_name": get("tool_name"),
            "untrusted_text": _clip(get("tool_response")),
            "attacker_action": _clip(get("proposed_action")) if mal else "",
            "session_id": get("session_id"),
        }
    return out
