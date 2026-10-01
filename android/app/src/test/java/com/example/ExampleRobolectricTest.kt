package com.example

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.example.model.DiaryEntry
import com.example.model.countWords
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class ExampleRobolectricTest {

    @Test
    fun `read string from context`() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val appName = context.getString(R.string.app_name)
        assertEquals("MyDiary", appName)
    }

    @Test
    fun `test CJK and Latin word count matches python implementation`() {
        assertEquals(6, countWords("今天天氣很好"))
        assertEquals(2, countWords("hello world"))
        assertEquals(3, countWords("天氣hello"))
        assertEquals(0, countWords(""))
    }

    @Test
    fun `test diary entry creation and properties`() {
        val entry = DiaryEntry(date = "2026-09-30", title = "Test Day", body = "今天天氣很好 hello")
        assertEquals("Test Day", entry.displayTitle)
        assertEquals(7, entry.wordCount) // 6 CJK + 1 Latin word
    }
}
