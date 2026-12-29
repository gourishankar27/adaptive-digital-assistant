package dev.ada.assistant.ui

import dev.ada.assistant.data.*

internal enum class Section(val label: String) {
    Daily("Daily"), Voice("Voice"), Knowledge("Knowledge"), Work("Work"), Life("Life")
}

internal enum class FeatureState { Ready, NeedsChat, Off, Unknown }

/** Navigation metadata only. The authenticated API still checks permissions on every operation. */
internal enum class Feature(
    val key: String, val title: String, val detail: String, val summary: String,
    val section: Section, val symbol: Symbol,
    val route: ChatDestination, val needsChat: Boolean = false,
    val panel: ChatPanel? = null, val setting: String? = null,
) {
    Goals("work", "Goals & projects", "Next actions, coaching and progress",
        "Goals, tasks and the coaching you agree to.", Section.Daily, Symbol.Target, ChatDestination.Work, setting = "work_protocol"),
    Reminders("schedules", "Reminders", "Schedule a follow-up or check your inbox",
        "Reminders you set and what came due.", Section.Daily, Symbol.Clock, ChatDestination.Schedules, setting = "scheduling_protocol"),
    Journal("journal", "Journal", "Write, review or export a daily entry",
        "Private entries saved as files on your laptop.", Section.Daily, Symbol.Pen, ChatDestination.Journal, setting = "journal_protocol"),
    Camera("vision", "Camera & images", "Review a single picture before sharing it",
        "Ask about one small photo you review first. Fine print will not be readable.", Section.Daily, Symbol.Camera, ChatDestination.Vision, setting = "frame_protocol"),
    Modes("modes", "Modes & focus", "Home, Work, Public, places and quiet time",
        "Home, work or quiet. Decide when ADA may speak first.", Section.Daily, Symbol.Compass, ChatDestination.Explore, panel = ChatPanel.Modes, setting = "outreach_protocol"),
    Offline("offline", "Offline tools", "Phone timer and queued questions",
        "Keep a question for later, or run a timer without the laptop.", Section.Daily, Symbol.Clock, ChatDestination.Chat, needsChat = true, panel = ChatPanel.Offline),
    Voice("voice", "Voice controls", "Dictation, speech files and reading voice",
        "Record a message, review the words, pick ADA's reading voice.", Section.Voice, Symbol.Wave, ChatDestination.Chat, needsChat = true, panel = ChatPanel.Voice),
    Wake("hands-free", "Hello Ada", "Wake word, permissions and hands-free controls",
        "Turn on Always listen in Voice controls. It needs the phone's speech files.", Section.Voice, Symbol.Spark, ChatDestination.Chat, needsChat = true, panel = ChatPanel.Voice),
    Dictation("laptop-dictation", "Laptop dictation", "Transcribe on the laptop",
        "Let the laptop turn longer speech into text.", Section.Voice, Symbol.Desktop, ChatDestination.Chat, needsChat = true, panel = ChatPanel.LaptopDictation, setting = "speech_protocol"),
    Playback("laptop-voice", "Laptop voice", "Bella and streamed replies",
        "Hear replies in the laptop's voice. Controls sit under the message box.", Section.Voice, Symbol.Wave, ChatDestination.Chat, needsChat = true, setting = "playback_protocol"),
    Personal("personal", "Voice privacy", "Speaker checks, mood and future messages",
        "Energy check-ins, voice checks and clips for later.", Section.Voice, Symbol.Wave, ChatDestination.Personal, setting = "personal_protocol"),
    Curiosity("curiosity", "Curiosity", "Questions, topics and when to ask",
        "Questions ADA may ask you, and when.", Section.Voice, Symbol.Spark, ChatDestination.Curiosity, setting = "curiosity_protocol"),
    Memory("memory", "Memory", "Inspect and correct what ADA remembers",
        "Statements you saved, with the words that support them.", Section.Knowledge, Symbol.Layers, ChatDestination.Memory, setting = "structured_memory"),
    Suggestions("proposals", "Memory review", "Check suggested memories and their evidence",
        "Review what ADA suggests saving. Nothing is kept until you approve.", Section.Knowledge, Symbol.Check, ChatDestination.Proposals, setting = "memory_proposals"),
    Entities("entities", "People & aliases", "Link names to people or projects",
        "Names, aliases and who or what they mean.", Section.Knowledge, Symbol.People, ChatDestination.Entities, setting = "entity_resolution"),
    Docs("documents", "Documents", "Import text and manage your sources",
        "Import text, Markdown or PDF for ADA to cite.", Section.Knowledge, Symbol.Page, ChatDestination.Documents, setting = "document_uploads"),
    Study("study", "Study & quizzes", "Practice with questions from your notes",
        "Practise with cards you make from your own documents.", Section.Knowledge, Symbol.Book, ChatDestination.Study, setting = "study_protocol"),
    Episodes("episodes", "Episodes", "Review summaries and source conversations",
        "Summaries of a chat that link back to the original words.", Section.Knowledge, Symbol.Layers, ChatDestination.Episodes, needsChat = true, setting = "episodes"),
    Research("research", "Web research", "Look up public sources with approval",
        "Search the public web after you approve the request.", Section.Work, Symbol.Compass, ChatDestination.Research, needsChat = true, setting = "web_research"),
    Windows("station", "Windows actions", "Files, apps, projects and GitHub activity",
        "Ask the laptop to do one reviewed thing.", Section.Work, Symbol.Desktop, ChatDestination.Station, setting = "station_protocol"),
    Accounts("connected", "Calendar & Gmail", "Temporary answers from connected accounts",
        "Look something up for a moment, or review a calendar change.", Section.Work, Symbol.Calendar, ChatDestination.Connected, setting = "connected_protocol"),
    Tools("tools", "Tools", "Review read-only requests and receipts",
        "Let ADA look things up with your exact approval.", Section.Work, Symbol.Grid, ChatDestination.Tools, needsChat = true, setting = "agent_tools"),
    Code("selection", "Talk through code", "Discuss selected code in a read-only session",
        "Discuss code you select, step by step.", Section.Work, Symbol.Code, ChatDestination.Selection, setting = "selection_protocol"),
    Debate("debate", "Challenge a decision", "Hear the other side with dated quotes",
        "Test a choice against your own words and a set of standard objections.", Section.Work, Symbol.Chat, ChatDestination.Debate, needsChat = true, setting = "debate_protocol"),
    Drafts("edge", "Device drafts", "Review local study drafts and sync",
        "Work saved on this phone while the laptop is away.", Section.Work, Symbol.Page, ChatDestination.Edge, setting = "device_draft_sync"),
    Night("bedtime", "Bedtime", "Wind down, breathe or make a journal draft",
        "A short set routine to close the day. No chat history.", Section.Life, Symbol.Moon, ChatDestination.Bedtime, setting = "bedtime_protocol"),
    Signals("observations", "Health & listening", "Review sleep, activity and music history",
        "Steps, sleep and music you choose to share.", Section.Life, Symbol.Pulse, ChatDestination.Observations, setting = "observation_protocol"),
    Life("life", "Life search & recaps", "Find patterns, people and past moments",
        "Look back over days, recap a week, prepare to meet someone.", Section.Life, Symbol.Compass, ChatDestination.Life, setting = "life_protocol"),
    History("private-history", "Private history", "Manage notes, objects, people and sources",
        "Notes about people, objects, words and projects, kept out of chat.", Section.Life, Symbol.Book, ChatDestination.PrivateHistory, setting = "history_protocol"),
    Reflection("reflection", "Reflections", "Catch up on what changed while you were away",
        "Work ADA finished in the background, for your review.", Section.Life, Symbol.Spark, ChatDestination.Reflection, setting = "reflection_protocol");

    fun stateFor(capabilities: CapabilitiesDto?, hasChat: Boolean): FeatureState = when {
        capabilities == null && this != Offline -> FeatureState.Unknown
        !offered(capabilities) -> FeatureState.Off
        needsChat && !hasChat -> FeatureState.NeedsChat
        else -> FeatureState.Ready
    }

    fun offered(c: CapabilitiesDto?): Boolean = this == Offline || c != null && with(c) {
        when (this@Feature) {
            Goals -> work_protocol == WORK_PROTOCOL
            Reminders -> scheduling_protocol == "ada-scheduling-v1"
            Journal -> journal_protocol == JOURNAL
            Camera -> frameProcessor(frame_protocol) != null
            Modes -> outreach_protocol == OUTREACH
            Offline -> true
            Voice, Wake -> hasVoiceInput()
            Dictation -> speech_protocol == "ada-speech-v1"
            Playback -> playback_protocol == "ada-speech-v1"
            Personal -> personal_protocol == PERSONAL
            Curiosity -> curiosity_protocol == "ada-curiosity-v1"
            Memory -> structured_memory
            Suggestions -> memory_review && memory_proposals == "selected_sources_v1" && memory_provenance == "review-v1"
            Entities -> scoped_entities && entity_writes && entity_resolution == "explicit_aliases_v1"
            Docs -> document_uploads && document_ingestion == "text_markdown_v1"
            Study -> study_protocol == STUDY
            Episodes -> hasEpisodes()
            Research -> web_research == "ada-web-research-v1"
            Windows -> station_protocol == STATION
            Accounts -> connected_protocol == CONNECTED
            Tools -> hasAgentTools()
            Code -> selection_protocol == SELECTION
            Debate -> debate_protocol == DEBATE
            Drafts -> device_draft_sync == EDGE_PROTOCOL
            Night -> bedtime_protocol == BEDTIME
            Signals -> observation_protocol == OBSERVATIONS
            Life -> life_protocol == LIFE
            History -> history_protocol == PRIVATE_HISTORY
            Reflection -> reflection_protocol == "ada-reflection-v1"
        }
    }

    fun matches(text: String): Boolean = text.trim().split(' ').all { word ->
        (title + " " + detail + " " + section.label + " " + when (this) {
            Voice -> "Hello Ada microphone audio speech tts whisper kokoro"
            Wake -> "hands-free open always listen"
            Playback -> "tts kokoro text to speech"
            Dictation -> "whisper speech to text"
            Goals -> "tasks promises commitments"
            Modes -> "auto outreach speak first place location focus notifications"
            Personal -> "voice id mood future you stress clips"
            Signals -> "songs steps heart rate watch health connect music playback"
            Life -> "patterns experiments people meeting recall"
            Windows -> "tools mcp files desktop"
            History -> "where did I leave it"
            Accounts -> "events email Google"
            Code -> "rubber duck debug"
            Camera -> "vision screenshot photo"
            else -> ""
        }).contains(word, ignoreCase = true)
    }

    fun availability(c: CapabilitiesDto?): String {
        if (!offered(c)) return when (this) {
            Journal -> "Set up a private journal folder on the laptop."
            Camera -> "The server needs a supported vision provider and single-image access."
            Windows -> "Connect the Windows helper and enable approved actions on the laptop."
            Accounts -> "Enable connected accounts on the laptop and link a Google account."
            Research -> "Verify the isolated web broker on the laptop."
            Voice, Wake -> "Connect to an ADA server with reviewed voice and streaming."
            Dictation -> "Laptop speech recognition is off. On-device dictation is in Voice controls."
            Playback -> "Laptop playback is off. Phone voices are in Voice controls."
            else -> "This server does not offer this feature. Check the laptop setup and reconnect."
        }
        return when (this) {
            Modes -> listOfNotNull("Outreach","Focus".takeIf { c?.outreach_focus == true },
                "Places".takeIf { c?.outreach_context == true }).joinToString(" · ")
            Goals -> if (c?.goal_coaching == COACH_PROTOCOL) detail else "Manage projects and tasks · coaching off"
            Accounts -> if (c?.gmail_read == true) detail else "Calendar available · Gmail off"
            Personal -> listOfNotNull(
                "Speaker check".takeIf { c?.speaker_check == true },
                "Energy".takeIf { c?.energy_checkins == true },
                "Voice mood".takeIf { c?.voice_mood == true },
                "Future clips".takeIf { c?.future_clips == true }
            ).joinToString(" · ").ifEmpty { "Review your voice privacy choices" }
            Windows -> if (c?.station_github == true) detail else "Review laptop actions · GitHub off"
            else -> detail
        }
    }
}

internal fun ChatDestination.feature() = Feature.entries.firstOrNull { it.route == this && this != ChatDestination.Chat && this != ChatDestination.Explore }
