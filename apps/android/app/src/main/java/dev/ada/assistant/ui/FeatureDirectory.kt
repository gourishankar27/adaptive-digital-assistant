package dev.ada.assistant.ui

import dev.ada.assistant.data.*

internal enum class Section(val label: String) {
    Daily("Daily"), Voice("Voice"), Knowledge("Knowledge"), Work("Work"), Life("Life")
}

/** Navigation metadata only. The authenticated API still checks permissions on every operation. */
internal enum class Feature(
    val title: String, val detail: String, val section: Section, val symbol: Symbol,
    val route: ChatDestination, val needsChat: Boolean = false,
) {
    Goals("Goals & projects", "Next actions, coaching and progress", Section.Daily, Symbol.Target, ChatDestination.Work),
    Reminders("Reminders", "Schedule a follow-up or check your inbox", Section.Daily, Symbol.Clock, ChatDestination.Schedules),
    Journal("Journal", "Write, review or export a daily entry", Section.Daily, Symbol.Pen, ChatDestination.Journal),
    Camera("Camera & images", "Review a single picture before sharing it", Section.Daily, Symbol.Camera, ChatDestination.Vision),
    Modes("Modes & focus", "Home, Work, Public, places and quiet time", Section.Daily, Symbol.Compass, ChatDestination.Explore),
    Offline("Offline tools", "Phone timer and queued questions", Section.Daily, Symbol.Clock, ChatDestination.Chat, true),
    Voice("Voice & Hello Ada", "Wake word, speech files, dictation and Bella", Section.Voice, Symbol.Wave, ChatDestination.Chat, true),
    Personal("Voice privacy", "Speaker checks, mood and future messages", Section.Voice, Symbol.Wave, ChatDestination.Personal),
    Curiosity("Curiosity", "Questions, topics and when to ask", Section.Voice, Symbol.Spark, ChatDestination.Curiosity),
    Memory("Memory", "Inspect and correct what ADA remembers", Section.Knowledge, Symbol.Layers, ChatDestination.Memory),
    Suggestions("Memory review", "Check suggested memories and their evidence", Section.Knowledge, Symbol.Check, ChatDestination.Proposals),
    Entities("People & aliases", "Link names to people or projects", Section.Knowledge, Symbol.People, ChatDestination.Entities),
    Docs("Documents", "Import text and manage your sources", Section.Knowledge, Symbol.Page, ChatDestination.Documents),
    Study("Study & quizzes", "Practice with questions from your notes", Section.Knowledge, Symbol.Book, ChatDestination.Study),
    Episodes("Episodes", "Review summaries and source conversations", Section.Knowledge, Symbol.Layers, ChatDestination.Episodes, true),
    Research("Web research", "Look up public sources with approval", Section.Work, Symbol.Compass, ChatDestination.Research, true),
    Windows("Windows actions", "Files, apps, projects and GitHub activity", Section.Work, Symbol.Desktop, ChatDestination.Station),
    Accounts("Calendar & Gmail", "Temporary answers from connected accounts", Section.Work, Symbol.Calendar, ChatDestination.Connected),
    Tools("Tools", "Review read-only requests and receipts", Section.Work, Symbol.Grid, ChatDestination.Tools, true),
    Code("Talk through code", "Discuss selected code in a read-only session", Section.Work, Symbol.Code, ChatDestination.Selection),
    Debate("Challenge a decision", "Hear the other side with dated quotes", Section.Work, Symbol.Chat, ChatDestination.Debate, true),
    Drafts("Device drafts", "Review local study drafts and sync", Section.Work, Symbol.Page, ChatDestination.Edge),
    Night("Bedtime", "Wind down, breathe or make a journal draft", Section.Life, Symbol.Moon, ChatDestination.Bedtime),
    Signals("Health & listening", "Review sleep, activity and music history", Section.Life, Symbol.Pulse, ChatDestination.Observations),
    Life("Life search & recaps", "Find patterns, people and past moments", Section.Life, Symbol.Compass, ChatDestination.Life),
    History("Private history", "Manage notes, objects, people and sources", Section.Life, Symbol.Book, ChatDestination.PrivateHistory),
    Reflection("Reflections", "Catch up on what changed while you were away", Section.Life, Symbol.Spark, ChatDestination.Reflection);

    fun offered(c: CapabilitiesDto?): Boolean = c != null && with(c) {
        when (this@Feature) {
            Goals -> work_protocol == WORK_PROTOCOL
            Reminders -> scheduling_protocol == "ada-scheduling-v1"
            Journal -> journal_protocol == JOURNAL
            Camera -> frameProcessor(frame_protocol) != null
            Modes -> outreach_protocol == OUTREACH
            Offline -> chat
            Voice -> hasVoiceInput()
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
            Voice -> "microphone audio speech tts whisper kokoro"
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
            Voice -> "Connect to an ADA server with reviewed voice and streaming."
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
