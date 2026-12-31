package dev.ada.assistant.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

/** Choices for a new reminder. The server still previews and checks every time before it is saved. */
internal object ReminderTimes {
    val wire: DateTimeFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm")

    fun parse(value: String): LocalDateTime? = runCatching { LocalDateTime.parse(value, wire) }.getOrNull()
    fun clock(is24: Boolean): String = if (is24) "HH:mm" else "h:mm a"

    /** "Thu, Dec 31, 2026 · 00:20" in place of the server's own notation, which is kept if it cannot be read. */
    fun label(local: String, is24: Boolean): String =
        parse(local)?.format(DateTimeFormatter.ofPattern("EEE, MMM d, yyyy · ${clock(is24)}")) ?: local

    fun label(at: Long, zone: String?, is24: Boolean): String {
        val place = runCatching { ZoneId.of(zone) }.getOrDefault(ZoneId.systemDefault())
        return label(LocalDateTime.ofInstant(Instant.ofEpochMilli(at), place).format(wire), is24)
    }

    fun now(zone: String): LocalDateTime = LocalDateTime.now(runCatching { ZoneId.of(zone) }.getOrDefault(ZoneId.systemDefault()))

    fun quick(now: LocalDateTime): List<Pair<String, LocalDateTime>> = buildList {
        val minute = now.withSecond(0).withNano(0)
        add("In 1 hour" to minute.plusHours(1))
        val evening = now.toLocalDate().atTime(18, 0)
        if (minute.isBefore(evening.minusHours(1))) add("This evening" to evening)
        add("Tomorrow morning" to now.toLocalDate().plusDays(1).atTime(9, 0))
    }

    /** Someone who picks 11 PM wants 11 PM. Widen the default hours, never narrow them. */
    fun hours(at: LocalTime, start: Int, end: Int): Pair<Int, Int> {
        val minute = at.hour * 60 + at.minute
        return minOf(start, minute) to maxOf(end, minOf(minute + 60, 1440))
    }

    /** Keeps the usual 30 days, or a week past the last planned day. The server allows 366 days. */
    fun expiry(usual: Instant, first: Instant, frequency: String, count: Int, now: Instant): String {
        val days = when (frequency) { "daily" -> count - 1; "weekly" -> 7 * (count - 1); else -> 0 }
        val needed = first.plusSeconds((days + 7) * 86400L)
        return minOf(maxOf(usual, needed), now.plusSeconds(365 * 86400L)).truncatedTo(java.time.temporal.ChronoUnit.MILLIS).toString()
    }
}

@OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)
@Composable internal fun ReminderTimePicker(value: String, zone: String, day: LocalDate? = null, change: (LocalDateTime) -> Unit) {
    val chosen = ReminderTimes.parse(value)
    val base = chosen ?: day?.atTime(9, 0) ?: ReminderTimes.now(zone).plusHours(1).withSecond(0).withNano(0)
    var choosing by remember { mutableStateOf<String?>(null) }
    val clock24 = android.text.format.DateFormat.is24HourFormat(LocalContext.current)
    val time = DateTimeFormatter.ofPattern(ReminderTimes.clock(clock24))
    Column(verticalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
        Text("When", style = MaterialTheme.typography.titleSmall)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
            ReminderTimes.quick(ReminderTimes.now(zone)).forEach { (label, at) -> AdaChoiceChip(chosen == at, label, { change(at) }) }
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(AdaSpacing.small)) {
            AdaOutlinedButton({ choosing = "date" }, Modifier.testTag("schedule-date")) {
                Text((chosen?.toLocalDate() ?: day)?.format(DateTimeFormatter.ofLocalizedDate(FormatStyle.FULL)) ?: "Choose a date")
            }
            AdaOutlinedButton({ choosing = "time" }, Modifier.testTag("schedule-time")) { Text(chosen?.format(time) ?: "Choose a time") }
        }
    }
    if (choosing == "date") {
        val picker = rememberDatePickerState(initialSelectedDateMillis = base.toLocalDate().atStartOfDay().toInstant(ZoneOffset.UTC).toEpochMilli())
        DatePickerDialog({ choosing = null }, confirmButton = {
            AdaTextButton({
                picker.selectedDateMillis?.let { change(Instant.ofEpochMilli(it).atOffset(ZoneOffset.UTC).toLocalDate().atTime(base.toLocalTime())) }
                choosing = null
            }, Modifier.testTag("schedule-date-ok")) { Text("Use this date") }
        }, dismissButton = { AdaTextButton({ choosing = null }) { Text("Cancel") } }) { DatePicker(picker) }
    }
    if (choosing == "time") {
        val picker = rememberTimePickerState(base.hour, base.minute, clock24)
        AlertDialog({ choosing = null }, confirmButton = {
            AdaTextButton({ change(base.toLocalDate().atTime(picker.hour, picker.minute)); choosing = null }, Modifier.testTag("schedule-time-ok")) { Text("Use this time") }
        }, dismissButton = { AdaTextButton({ choosing = null }) { Text("Cancel") } }, text = { TimePicker(picker) })
    }
}
