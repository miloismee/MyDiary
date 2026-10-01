package com.example.model

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import java.util.regex.Pattern

data class DiaryEntry(
    val id: String = UUID.randomUUID().toString().replace("-", "").take(12),
    var date: String = todayStr(),
    var title: String = "",
    var body: String = "",
    var createdAt: String = nowIso(),
    var updatedAt: String = nowIso()
) {
    val wordCount: Int
        get() = countWords(body)

    val displayTitle: String
        get() = title.trim().ifEmpty { "(Untitled)" }

    val listText: String
        get() = "$date - $displayTitle"

    fun isEmpty(): Boolean = title.trim().isEmpty() && body.trim().isEmpty()

    fun matches(needle: String): Boolean {
        if (needle.isBlank()) return true
        val lower = needle.lowercase(Locale.ROOT)
        return date.lowercase(Locale.ROOT).contains(lower) ||
                title.lowercase(Locale.ROOT).contains(lower) ||
                body.lowercase(Locale.ROOT).contains(lower)
    }

    fun clone(): DiaryEntry = copy()
}

private val CJK_PATTERN = Pattern.compile(
    "[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]"
)
private val CJK_PUNCT_PATTERN = Pattern.compile(
    "[\u3000-\u303f\uff00-\uffef]"
)
private val LATIN_PATTERN = Pattern.compile(
    "[A-Za-z0-9\u00c0-\u024f']+"
)
private val WHITESPACE_PATTERN = Pattern.compile("\\s+")

/**
 * Counts words identically to the Python MyDiary software:
 * Each CJK character (excluding punctuation) is counted as 1 word.
 * Each Latin word is counted as 1 word.
 */
fun countWords(text: String): Int {
    if (text.isEmpty()) return 0
    var total = 0
    val lines = text.split("\n")
    for (line in lines) {
        val chunks = WHITESPACE_PATTERN.split(line)
        for (chunk in chunks) {
            if (chunk.isEmpty()) continue
            val cleaned = CJK_PUNCT_PATTERN.matcher(chunk).replaceAll("")
            val cjkMatcher = CJK_PATTERN.matcher(cleaned)
            while (cjkMatcher.find()) {
                total++
            }
            val latinMatcher = LATIN_PATTERN.matcher(cleaned)
            while (latinMatcher.find()) {
                total++
            }
        }
    }
    return total
}

fun todayStr(): String {
    val sdf = SimpleDateFormat("yyyy-MM-dd", Locale.US)
    return sdf.format(Date())
}

fun nowIso(): String {
    val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US)
    return sdf.format(Date())
}
