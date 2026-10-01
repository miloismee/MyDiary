package com.example.ui.dialogs

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MenuAnchorType
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.analysis.ALL_PERIODS
import com.example.analysis.DAY
import com.example.analysis.GRANULARITY_LABELS
import com.example.analysis.MONTH
import com.example.analysis.YEAR
import com.example.analysis.availablePeriods
import com.example.viewmodel.DiaryViewModel
import java.text.NumberFormat
import java.util.Locale

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StatsDialog(
    viewModel: DiaryViewModel,
    onDismiss: () -> Unit
) {
    val entries by viewModel.entries.collectAsState()
    val availableYears = remember(entries) { availablePeriods(entries) }

    var selectedPeriod by remember { mutableStateOf(ALL_PERIODS) }
    var selectedGranularity by remember { mutableStateOf(YEAR) }

    var periodExpanded by remember { mutableStateOf(false) }
    var granularityExpanded by remember { mutableStateOf(false) }

    val stats = remember(entries, selectedPeriod, selectedGranularity) {
        viewModel.calculateStats(selectedGranularity, selectedPeriod)
    }

    val numFmt = remember { NumberFormat.getNumberInstance(Locale.US) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Text("Statistics & Word Counts", fontWeight = FontWeight.Bold)
        },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState())
            ) {
                // Controls Row: Period & Granularity
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    // Period dropdown
                    ExposedDropdownMenuBox(
                        expanded = periodExpanded,
                        onExpandedChange = { periodExpanded = !periodExpanded },
                        modifier = Modifier.weight(1f)
                    ) {
                        OutlinedTextField(
                            value = if (selectedPeriod == ALL_PERIODS) "All periods" else selectedPeriod,
                            onValueChange = {},
                            readOnly = true,
                            label = { Text("Period") },
                            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = periodExpanded) },
                            modifier = Modifier
                                .menuAnchor(MenuAnchorType.PrimaryNotEditable)
                                .testTag("period_dropdown")
                        )
                        ExposedDropdownMenu(
                            expanded = periodExpanded,
                            onDismissRequest = { periodExpanded = false }
                        ) {
                            availableYears.forEach { p ->
                                DropdownMenuItem(
                                    text = { Text(if (p == ALL_PERIODS) "All periods" else p) },
                                    onClick = {
                                        selectedPeriod = p
                                        periodExpanded = false
                                    }
                                )
                            }
                        }
                    }

                    // Granularity dropdown
                    ExposedDropdownMenuBox(
                        expanded = granularityExpanded,
                        onExpandedChange = { granularityExpanded = !granularityExpanded },
                        modifier = Modifier.weight(1f)
                    ) {
                        OutlinedTextField(
                            value = GRANULARITY_LABELS[selectedGranularity] ?: "By year",
                            onValueChange = {},
                            readOnly = true,
                            label = { Text("Group by") },
                            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = granularityExpanded) },
                            modifier = Modifier
                                .menuAnchor(MenuAnchorType.PrimaryNotEditable)
                                .testTag("granularity_dropdown")
                        )
                        ExposedDropdownMenu(
                            expanded = granularityExpanded,
                            onDismissRequest = { granularityExpanded = false }
                        ) {
                            listOf(YEAR, MONTH, DAY).forEach { g ->
                                DropdownMenuItem(
                                    text = { Text(GRANULARITY_LABELS[g] ?: g) },
                                    onClick = {
                                        selectedGranularity = g
                                        granularityExpanded = false
                                    }
                                )
                            }
                        }
                    }
                }

                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text = "Range: ${stats.spanLabel} (${stats.calendarDays} calendar days, ${stats.activeDays} with entries)",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )

                Spacer(modifier = Modifier.height(12.dp))

                // Stat Cards
                Text("Overview", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
                Spacer(modifier = Modifier.height(6.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    StatCard("Total Words", numFmt.format(stats.totalWords), modifier = Modifier.weight(1f))
                    StatCard("Total Entries", numFmt.format(stats.totalEntries), modifier = Modifier.weight(1f))
                }

                Spacer(modifier = Modifier.height(6.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    StatCard("Avg / Entry", "%.1f".format(stats.averagePerEntry), modifier = Modifier.weight(1f))
                    StatCard("Avg / Active Day", "%.1f".format(stats.averagePerActiveDay), modifier = Modifier.weight(1f))
                }

                Spacer(modifier = Modifier.height(6.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    StatCard("Active Days", "${stats.activeDays} days", modifier = Modifier.weight(1f))
                    val best = stats.bestBucket
                    StatCard("Busiest Period", if (best != null) "${best.label} (${numFmt.format(best.words)})" else "-", modifier = Modifier.weight(1f))
                }

                Spacer(modifier = Modifier.height(14.dp))

                // Distribution Bar Chart
                Text("Word Count Distribution", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
                Spacer(modifier = Modifier.height(6.dp))

                if (stats.buckets.isEmpty()) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(120.dp)
                            .background(MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(8.dp)),
                        contentAlignment = Alignment.Center
                    ) {
                        Text("No entries to display", style = MaterialTheme.typography.bodyMedium)
                    }
                } else {
                    WordCountBarChart(stats.buckets.reversed(), MaterialTheme.colorScheme.primary)
                }

                Spacer(modifier = Modifier.height(14.dp))

                // Breakdown Table
                Text("Breakdown", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
                Spacer(modifier = Modifier.height(6.dp))

                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(6.dp))
                ) {
                    // Header
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(topStart = 6.dp, topEnd = 6.dp))
                            .padding(8.dp)
                    ) {
                        Text("Period", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1.2f))
                        Text("Entries", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold, textAlign = TextAlign.End, modifier = Modifier.weight(0.8f))
                        Text("Words", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold, textAlign = TextAlign.End, modifier = Modifier.weight(1f))
                        Text("Avg", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold, textAlign = TextAlign.End, modifier = Modifier.weight(0.8f))
                        Text("Share", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold, textAlign = TextAlign.End, modifier = Modifier.weight(0.8f))
                    }

                    val totalW = stats.totalWords.coerceAtLeast(1)
                    stats.buckets.forEachIndexed { index, bucket ->
                        val share = (bucket.words.toDouble() / totalW) * 100
                        val rowBg = if (index % 2 == 1) MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.3f) else Color.Transparent
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(rowBg)
                                .padding(horizontal = 8.dp, vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(bucket.label, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1.2f))
                            Text(numFmt.format(bucket.entries), style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.End, modifier = Modifier.weight(0.8f))
                            Text(numFmt.format(bucket.words), style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.End, modifier = Modifier.weight(1f))
                            Text("%.1f".format(bucket.averagePerEntry), style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.End, modifier = Modifier.weight(0.8f))
                            Text("%.1f%%".format(share), style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.End, modifier = Modifier.weight(0.8f))
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton(
                onClick = onDismiss,
                modifier = Modifier.testTag("close_stats_dialog")
            ) {
                Text("Close")
            }
        }
    )
}

@Composable
fun StatCard(label: String, value: String, modifier: Modifier = Modifier) {
    Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
        shape = RoundedCornerShape(8.dp),
        modifier = modifier
    ) {
        Column(modifier = Modifier.padding(10.dp)) {
            Text(value, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
            Spacer(modifier = Modifier.height(2.dp))
            Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.secondary)
        }
    }
}

@Composable
fun WordCountBarChart(
    buckets: List<com.example.analysis.Bucket>,
    barColor: Color
) {
    var selectedIndex by remember { mutableStateOf<Int?>(null) }
    val maxWords = remember(buckets) { buckets.maxOfOrNull { it.words }?.coerceAtLeast(1) ?: 1 }

    Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f)),
        shape = RoundedCornerShape(8.dp),
        modifier = Modifier
            .fillMaxWidth()
            .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(8.dp))
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            if (selectedIndex != null && selectedIndex!! in buckets.indices) {
                val b = buckets[selectedIndex!!]
                Text(
                    text = "${b.label}: ${b.words} words (${b.entries} entries)",
                    style = MaterialTheme.typography.bodySmall,
                    fontWeight = FontWeight.Bold,
                    color = MaterialTheme.colorScheme.primary
                )
            } else {
                Text(
                    text = "Tap a bar to see details",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }

            Spacer(modifier = Modifier.height(8.dp))

            Canvas(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(140.dp)
                    .pointerInput(buckets) {
                        detectTapGestures { offset ->
                            val count = buckets.size
                            if (count > 0) {
                                val slotWidth = size.width / count
                                val idx = (offset.x / slotWidth).toInt().coerceIn(0, count - 1)
                                selectedIndex = idx
                            }
                        }
                    }
            ) {
                val canvasW = size.width
                val canvasH = size.height
                val count = buckets.size
                val slotW = canvasW / count.toFloat()
                val barW = (slotW * 0.7f).coerceIn(4f, 40f)

                for (i in 0 until count) {
                    val b = buckets[i]
                    val fraction = (b.words.toFloat() / maxWords.toFloat()).coerceIn(0f, 1f)
                    val barH = (canvasH * fraction).coerceAtLeast(4f)
                    val x = i * slotW + (slotW - barW) / 2f
                    val y = canvasH - barH

                    val color = if (selectedIndex == i) barColor else barColor.copy(alpha = 0.8f)
                    drawRoundRect(
                        color = color,
                        topLeft = Offset(x, y),
                        size = Size(barW, barH),
                        cornerRadius = CornerRadius(2.dp.toPx(), 2.dp.toPx())
                    )
                }
            }
        }
    }
}
