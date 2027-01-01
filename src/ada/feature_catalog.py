"""Only implemented features can be advertised by a running installation."""

from dataclasses import dataclass
from graphlib import TopologicalSorter


@dataclass(frozen=True)
class Feature:
    label: str
    page: str = "mind"
    requires: tuple[str, ...] = ()
    discretionary: bool = True
    device: str | None = None


CATALOG = {
    "demo": Feature("Open the fictional rover demo", discretionary=False),
    "recovery": Feature(
        "Rehearse encrypted recovery", requires=("backup_state",), discretionary=False
    ),
    "growth": Feature("Compare recent weeks", requires=("time_sense",), discretionary=False),
    "routines": Feature(
        "Owner routines",
        page="laptop",
        requires=("commands",),
        device="windows",
        discretionary=False,
    ),
    "resume": Feature(
        "Remember my place",
        page="laptop",
        requires=("music",),
        device="windows",
        discretionary=False,
    ),
    "music": Feature(
        "Choose a recording",
        page="laptop",
        requires=("commands",),
        device="windows",
        discretionary=False,
    ),
    "weather": Feature(
        "Weather for a chosen town", page="laptop", device="windows", discretionary=False
    ),
    "commands": Feature(
        "Direct Windows commands and timers", page="laptop", device="windows", discretionary=False
    ),
    "desktop_wake": Feature(
        "Wake by voice on this PC", page="laptop", device="windows", discretionary=False
    ),
    "mic_check": Feature("Check my microphone", discretionary=False),
    "continue_thought": Feature(
        "Continuous drafts and sentence resume", requires=("talk_flow",), discretionary=False
    ),
    "talk_flow": Feature(
        "Join unfinished thoughts and vary repeated explanations",
        requires=("said_by",),
        discretionary=False,
    ),
    "weekly": Feature("Review what changed my mind", requires=("mind", "time_sense")),
    "customs": Feature("Welcome shared customs", requires=("mind", "said_by")),
    "drawings": Feature("Draw interactive examples", discretionary=False),
    "shelf": Feature("Create and revise work on a shelf", requires=("mind",)),
    "diary": Feature("Build days from my own sources", requires=("said_by", "time_sense")),
    "followups": Feature(
        "Invite me back to a topic", requires=("said_by", "time_sense", "quiet_notices")
    ),
    "look_up": Feature(
        "Review optional Wikimedia lookups",
        page="documents",
        requires=("documents", "time_sense"),
        discretionary=False,
    ),
    "notebook": Feature("Compare predictions and investigate approved studies"),
    "books": Feature(
        "Read books within approved chapters",
        page="documents",
        requires=("documents",),
        discretionary=False,
    ),
    "self_study": Feature("Let ADA study selected documents", requires=("documents",)),
    "curiosity_open": Feature("Let ADA choose questions", requires=("said_by",)),
    "life": Feature("Review recaps, bedtime and practice", discretionary=False),
    "documents": Feature(
        "Read documents and review public research", page="documents", discretionary=False
    ),
    "backup_state": Feature(
        "Inspect nightly backup milestones", requires=("trace",), discretionary=False
    ),
    "voice_ready": Feature(
        "Prepare shared speech on demand", page="laptop", device="windows", discretionary=False
    ),
    "step_aside": Feature(
        "Let this laptop rest Breeze", page="laptop", device="windows", discretionary=False
    ),
    "free_memory": Feature(
        "Review laptop memory and close selected windows",
        page="laptop",
        device="windows",
        discretionary=False,
    ),
    "background": Feature(
        "Run granted jobs overnight", requires=("time_sense",), discretionary=False
    ),
    "workshop": Feature(
        "Test fictional cases", page="workshop", requires=("mind",), discretionary=False
    ),
    "opinions": Feature(
        "Form views from arguments you select", requires=("said_by", "memory_changes", "forget")
    ),
    "style": Feature(
        "Try teaching methods from explicit feedback",
        requires=("forget", "memory_changes", "said_by", "time_sense"),
    ),
    "own_promises": Feature(
        "Track commitments in ADA’s answers", requires=("mind", "time_sense", "said_by")
    ),
    "patterns": Feature(
        "Notice repeated goals in approved overnight chats",
        requires=(
            "night_memory",
            "forget",
            "memory_changes",
            "said_by",
            "word_fixes",
            "time_sense",
        ),
    ),
    "routine_activity": Feature(
        "Include study practice, focus starts and completed tasks",
        requires=(
            "patterns",
            "time_sense",
            "night_memory",
            "forget",
            "memory_changes",
            "said_by",
            "word_fixes",
        ),
    ),
    "memory_test": Feature("Test recall of selected facts", requires=("sureness", "forget")),
    "night_memory": Feature(
        "Review selected chats during quiet hours",
        requires=("forget", "memory_changes", "said_by", "word_fixes"),
    ),
    "auto_memory": Feature(
        "Automatically save clear facts from approved chats",
        requires=("night_memory", "forget", "memory_changes", "said_by", "word_fixes"),
    ),
    "recall": Feature(
        "Pin essential memories", requires=("forget", "sureness", "said_by"), discretionary=False
    ),
    "recall_sleep": Feature(
        "Lower recall priority until direct use",
        requires=("recall", "forget", "sureness", "said_by"),
        discretionary=False,
    ),
    "recall_link": Feature(
        "Offer one relevant connection",
        requires=("recall", "forget", "sureness", "said_by", "mind"),
    ),
    "memory_checks": Feature(
        "Check for inconsistent memories", requires=("forget", "memory_changes")
    ),
    "sureness": Feature(
        "Show source age and reconfirm facts", requires=("forget",), discretionary=False
    ),
    "memory_changes": Feature(
        "Explain and reverse memory changes", requires=("forget",), discretionary=False
    ),
    "forget": Feature("Forget and recover memories", discretionary=False),
    "dictionary": Feature(
        "Define technical terms in Words",
        requires=("mind", "said_by", "word_fixes", "corrections"),
        discretionary=False,
    ),
    "global_dictionary": Feature(
        "Include separately entered personal terms",
        requires=("dictionary", "mind", "said_by", "word_fixes", "corrections"),
        discretionary=False,
    ),
    "corrections": Feature(
        "Review meanings I correct in conversation", requires=("mind", "said_by")
    ),
    "auto_meanings": Feature(
        "Accept my explicit definitions for this space", requires=("corrections", "mind", "said_by")
    ),
    "word_fixes": Feature(
        "Review corrections to dictated words", requires=("said_by",), discretionary=False
    ),
    "scheduling": Feature(
        "Review reminders and commitments", requires=("said_by", "time_sense"), discretionary=False
    ),
    "edge_panel": Feature(
        "Dock the active chat on this laptop", requires=("status",), discretionary=False
    ),
    "search": Feature("Search this space from Ctrl+K", discretionary=False),
    "moves": Feature(
        "Bring decisions together in Today", requires=("status",), discretionary=False
    ),
    "trace": Feature("Inspect answers and run check-up", requires=("status",), discretionary=False),
    "quiet_notices": Feature(
        "Consolidate notifications and check before opening", discretionary=False
    ),
    "status": Feature("Show live activity and decision details", discretionary=False),
    "honest_friend": Feature(
        "Ask for a second look and protect sensitive turns",
        requires=("said_by",),
        discretionary=False,
    ),
    "mind": Feature("Keep a private record of optional decisions"),
    "ideas": Feature(
        "Let ADA offer an idea when there is an opening", requires=("mind", "said_by")
    ),
    "time_sense": Feature("Use local time and dates in replies", discretionary=False),
    "said_by": Feature("Distinguish my words from pasted text", discretionary=False),
    "goal_coaching_v1": Feature(
        "Offer help with an agreed goal during chat", requires=("mind", "said_by")
    ),
}


def _prerequisites():
    """Fail on a cycle or unknown dependency before any grant can be evaluated."""
    resolved = {}
    graph = {k: f.requires for k, f in CATALOG.items()}
    for name in TopologicalSorter(graph).static_order():
        direct = graph[name]
        indirect = (ancestor for dep in direct for ancestor in resolved[dep])
        resolved[name] = tuple(dict.fromkeys((*indirect, *direct)))
    return resolved


PREREQUISITES = _prerequisites()


def manifest(raw: str) -> frozenset[str]:
    if not raw.strip():
        return frozenset()
    names = [name.strip() for name in raw.split(",")]
    if len(set(names)) != len(names) or any(name not in CATALOG for name in names):
        raise ValueError("ADA_FEATURES must list distinct supported names from ada.feature_catalog")
    return frozenset(names) | {"mind"}
