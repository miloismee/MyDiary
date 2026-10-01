package com.example.analysis

import com.example.model.DiaryEntry
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

const val YEAR = "year"
const val MONTH = "month"
const val DAY = "day"
const val ALL_PERIODS = "all"

val GRANULARITY_LABELS = mapOf(
    YEAR to "By year",
    MONTH to "By month",
    DAY to "By day"
)

data class Bucket(
    val key: String,
    val label: String,
    var words: Int = 0,
    var entries: Int = 0,
    val days: MutableSet<String> = mutableSetOf()
) {
    val averagePerEntry: Double
        get() = if (entries > 0) words.toDouble() / entries else 0.0
}

data class Stats(
    val granularity: String,
    val label: String,
    val buckets: List<Bucket>,
    val totalWords: Int,
    val totalEntries: Int,
    val activeDays: Int,
    val calendarDays: Int,
    val spanLabel: String
) {
    val averagePerEntry: Double
        get() = if (totalEntries > 0) totalWords.toDouble() / totalEntries else 0.0

    val averagePerActiveDay: Double
        get() = if (activeDays > 0) totalWords.toDouble() / activeDays else 0.0

    val averagePerCalendarDay: Double
        get() = if (calendarDays > 0) totalWords.toDouble() / calendarDays else 0.0

    val bestBucket: Bucket?
        get() = buckets.maxByOrNull { it.words }
}

fun analyse(
    entries: Collection<DiaryEntry>,
    granularity: String = YEAR,
    period: String = ALL_PERIODS
): Stats {
    val selected = entries.filter {
        isValidDate(it.date) && (period == ALL_PERIODS || it.date.startsWith(period))
    }

    val grouped = mutableMapOf<String, Bucket>()
    for (entry in selected) {
        val (key, label) = bucketKey(entry.date, granularity)
        val bucket = grouped.getOrPut(key) { Bucket(key = key, label = label) }
        bucket.words += entry.wordCount
        bucket.entries += 1
        bucket.days.add(entry.date)
    }

    val buckets = grouped.values.sortedByDescending { it.key }
    val totalWords = buckets.sumOf { it.words }
    val totalEntries = buckets.sumOf { it.entries }
    val activeDays = selected.map { it.date }.toSet().size

    val dates = selected.mapNotNull { parseDate(it.date) }
    val firstDate = dates.minOrNull()
    val lastDate = dates.maxOrNull()
    val calendarDays = if (firstDate != null && lastDate != null) {
        val diff = (lastDate.time - firstDate.time) / (1000 * 60 * 60 * 24)
        (diff + 1).toInt().coerceAtLeast(1)
    } else {
        0
    }

    val span = spanLabel(firstDate, lastDate)

    return Stats(
        granularity = granularity,
        label = span,
        buckets = buckets,
        totalWords = totalWords,
        totalEntries = totalEntries,
        activeDays = activeDays,
        calendarDays = calendarDays,
        spanLabel = span
    )
}

fun availablePeriods(entries: Collection<DiaryEntry>): List<String> {
    val years = entries.mapNotNull {
        if (it.date.length >= 4 && it.date.take(4).all { c -> c.isDigit() }) {
            it.date.take(4)
        } else null
    }.toSet().sortedDescending()
    return listOf(ALL_PERIODS) + years
}

private fun bucketKey(dateStr: String, granularity: String): Pair<String, String> {
    val parsed = parseDate(dateStr) ?: return Pair(dateStr, dateStr)
    return when (granularity) {
        YEAR -> {
            val sdf = SimpleDateFormat("yyyy", Locale.US)
            val yr = sdf.format(parsed)
            Pair(yr, yr)
        }
        MONTH -> {
            val keyFmt = SimpleDateFormat("yyyy-MM", Locale.US)
            val lblFmt = SimpleDateFormat("yyyy MMM", Locale.US)
            Pair(keyFmt.format(parsed), lblFmt.format(parsed))
        }
        else -> {
            val keyFmt = SimpleDateFormat("yyyy-MM-dd", Locale.US)
            val lblFmt = SimpleDateFormat("MM-dd", Locale.US)
            Pair(keyFmt.format(parsed), lblFmt.format(parsed))
        }
    }
}

private fun spanLabel(first: Date?, last: Date?): String {
    if (first == null || last == null) return "No data"
    val sdf = SimpleDateFormat("yyyy-MM-dd", Locale.US)
    return if (first == last) {
        sdf.format(first)
    } else {
        "${sdf.format(first)} ~ ${sdf.format(last)}"
    }
}

private fun isValidDate(dateStr: String): Boolean {
    return parseDate(dateStr) != null
}

private fun parseDate(dateStr: String): Date? {
    return try {
        val sdf = SimpleDateFormat("yyyy-MM-dd", Locale.US)
        sdf.isLenient = false
        sdf.parse(dateStr)
    } catch (e: Exception) {
        null
    }
}
