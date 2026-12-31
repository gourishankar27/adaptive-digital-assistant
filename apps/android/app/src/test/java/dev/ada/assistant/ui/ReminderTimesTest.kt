package dev.ada.assistant.ui

import java.time.LocalDateTime
import java.time.LocalTime
import org.junit.Assert.*
import org.junit.Test

class ReminderTimesTest {
    private fun at(value: String) = LocalDateTime.parse(value)

    @Test fun quickChoicesStayInTheFutureAcrossTheDay() {
        for (hour in 0..23) for (minute in listOf(0, 29, 59)) {
            val now = at("2026-12-31T00:00").plusHours(hour.toLong()).plusMinutes(minute.toLong()).plusSeconds(40)
            ReminderTimes.quick(now).forEach { (label, time) -> assertTrue("$label at $now", time.isAfter(now)) }
        }
        assertEquals(listOf("In 1 hour", "This evening", "Tomorrow morning"), ReminderTimes.quick(at("2026-12-31T10:15")).map { it.first })
        assertEquals(listOf(at("2027-01-01T00:30"), at("2027-01-01T09:00")), ReminderTimes.quick(at("2026-12-31T23:30")).map { it.second })
    }

    @Test fun aChosenLateOrEarlyTimeIsAllowedWithoutNarrowingTheHours() {
        assertEquals(480 to 1320, ReminderTimes.hours(LocalTime.of(12, 0), 480, 1320))
        assertEquals(480 to 1440, ReminderTimes.hours(LocalTime.of(23, 30), 480, 1320))
        assertEquals(480 to 1380, ReminderTimes.hours(LocalTime.of(22, 0), 480, 1320))
        assertEquals(0 to 1320, ReminderTimes.hours(LocalTime.MIDNIGHT, 480, 1320))
        for (m in 0 until 1440) ReminderTimes.hours(LocalTime.of(m / 60, m % 60), 480, 1320).let { (a, b) -> assertTrue(m in a until b && b <= 1440) }
    }

    @Test fun expiryCoversTheLastPlannedDayWithinTheServerLimit() {
        val now = java.time.Instant.parse("2026-12-31T00:00:00Z"); val usual = now.plusSeconds(30 * 86400L)
        assertEquals(usual.toString(), ReminderTimes.expiry(usual, now.plusSeconds(3600), "once", 1, now))
        assertEquals("2027-03-08T00:00:00Z", ReminderTimes.expiry(usual, java.time.Instant.parse("2027-03-01T00:00:00Z"), "once", 1, now))
        assertEquals("2027-03-12T00:00:00Z", ReminderTimes.expiry(usual, java.time.Instant.parse("2027-01-01T00:00:00Z"), "weekly", 10, now))
        assertEquals("2027-12-31T00:00:00Z", ReminderTimes.expiry(usual, now, "weekly", 100, now))
    }

    @Test fun wireFormatRoundTripsAndRejectsPartialText() {
        assertEquals("2026-12-31T09:05", at("2026-12-31T09:05:59").format(ReminderTimes.wire))
        assertEquals(at("2026-12-31T09:05"), ReminderTimes.parse("2026-12-31T09:05"))
        assertNull(ReminderTimes.parse("2026-12-31"))
    }

    @Test fun labelsReadLikeADateInTheRemindersOwnZone() {
        val before = java.util.Locale.getDefault()
        try {
            java.util.Locale.setDefault(java.util.Locale.US)
            assertEquals("Thu, Dec 31, 2026 · 00:20", ReminderTimes.label("2026-12-31T00:20", true))
            assertEquals("Thu, Dec 31, 2026 · 12:20 AM", ReminderTimes.label("2026-12-31T00:20", false))
            val instant = java.time.Instant.parse("2026-12-31T07:20:00Z").toEpochMilli()
            assertEquals("Thu, Dec 31, 2026 · 00:20", ReminderTimes.label(instant, "America/Phoenix", true))
            assertEquals("something else", ReminderTimes.label("something else", true))
        } finally { java.util.Locale.setDefault(before) }
    }
}
