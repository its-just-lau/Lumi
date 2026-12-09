package com.lumi.app.features.calendar

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lumi.app.core.components.LumiTextField
import com.lumi.app.core.components.FORMATO_HORA_12_HORAS
import com.lumi.app.core.components.LumiTimePickerDialog
import com.lumi.app.ui.theme.LumiColors
import java.time.LocalDate
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import java.util.Locale
import androidx.compose.ui.res.stringResource
import com.lumi.app.R
import com.lumi.app.core.i18n.AppText

/** Formulario para crear un evento en Google Calendar en la fecha seleccionada. */
@Composable
fun EventDialog(
    date: LocalDate,
    saving: Boolean,
    onDismiss: () -> Unit,
    onSave: (title: String, description: String, allDay: Boolean, start: LocalTime, end: LocalTime) -> Unit,
    initial: CalendarEvent? = null,
    onDelete: (() -> Unit)? = null
) {
    fun parseTime(text: String?): LocalTime? =
        try { text?.let { LocalTime.parse(it) } } catch (e: Exception) { null }

    var title by remember(initial?.id) { mutableStateOf(initial?.title ?: "") }
    var description by remember(initial?.id) { mutableStateOf(initial?.description ?: "") }
    var allDay by remember(initial?.id) { mutableStateOf(initial != null && initial.time == null) }
    var start by remember(initial?.id) { mutableStateOf(parseTime(initial?.time) ?: LocalTime.of(9, 0)) }
    var end by remember(initial?.id) {
        mutableStateOf(
            parseTime(initial?.endTime)
                ?: parseTime(initial?.time)?.plusHours(1)
                ?: LocalTime.of(10, 0)
        )
    }
    var confirmDelete by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var timePickerTarget by remember { mutableStateOf<EventTimeTarget?>(null) }

    val dateText = date.format(
        DateTimeFormatter.ofPattern(AppText.get(R.string.pattern_event_date), androidx.compose.ui.text.intl.Locale.current.platformLocale)
    ).replaceFirstChar { it.uppercase() }

    AlertDialog(
        onDismissRequest = { if (!saving) onDismiss() },
        containerColor = LumiColors.White,
        title = {
            Text(
                text = stringResource(if (initial == null) R.string.nuevo_evento else R.string.editar_evento),
                color = LumiColors.Dark,
                fontWeight = FontWeight.Bold
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    text = stringResource(R.string.google_calendar, dateText),
                    fontSize = 13.sp,
                    color = LumiColors.Dark.copy(alpha = 0.7f)
                )

                LumiTextField(
                    value = title,
                    onValueChange = {
                        title = it
                        error = null
                    },
                    label = stringResource(R.string.titulo)
                )

                LumiTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = stringResource(R.string.descripcion_opcional)
                )

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = stringResource(R.string.todo_el_dia),
                        modifier = Modifier.weight(1f),
                        color = LumiColors.Dark
                    )
                    Switch(
                        checked = allDay,
                        onCheckedChange = { allDay = it },
                        colors = SwitchDefaults.colors(
                            checkedTrackColor = LumiColors.YellowStrong,
                            checkedThumbColor = LumiColors.Dark
                        )
                    )
                }

                if (!allDay) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        OutlinedButton(
                            onClick = {
                                timePickerTarget = EventTimeTarget.START
                            },
                            modifier = Modifier.weight(1f)
                        ) {
                            Text(
                                stringResource(
                                    R.string.inicio_2,
                                    start.format(FORMATO_HORA_12_HORAS)
                                ),
                                color = LumiColors.Dark
                            )
                        }

                        OutlinedButton(
                            onClick = {
                                timePickerTarget = EventTimeTarget.END
                            },
                            modifier = Modifier.weight(1f)
                        ) {
                            Text(
                                stringResource(
                                    R.string.fin,
                                    end.format(FORMATO_HORA_12_HORAS)
                                ),
                                color = LumiColors.Dark
                            )
                        }
                    }
                }

                error?.let {
                    Text(
                        text = it,
                        fontSize = 13.sp,
                        color = androidx.compose.ui.graphics.Color(0xFFD32F2F)
                    )
                }
            }
        },
        confirmButton = {
            TextButton(
                enabled = !saving,
                onClick = {
                    when {
                        title.isBlank() -> error = AppText.get(R.string.escribe_un_titulo_para_el)
                        !allDay && !end.isAfter(start) ->
                            error = AppText.get(R.string.la_hora_de_fin_debe)
                        else -> onSave(title, description, allDay, start, end)
                    }
                }
            ) {
                Text(
                    text = if (saving) "Guardando..." else stringResource(R.string.guardar),
                    color = LumiColors.YellowStrong,
                    fontWeight = FontWeight.Bold
                )
            }
        },
        dismissButton = {
            Row {
                if (initial != null && onDelete != null) {
                    TextButton(onClick = { confirmDelete = true }, enabled = !saving) {
                        Text(
                            stringResource(R.string.eliminar),
                            color = androidx.compose.ui.graphics.Color(0xFFD32F2F)
                        )
                    }
                }
                TextButton(onClick = onDismiss, enabled = !saving) {
                    Text(stringResource(R.string.cancelar), color = LumiColors.Dark)
                }
            }
        }
    )

    if (confirmDelete && onDelete != null) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            containerColor = LumiColors.White,
            title = {
                Text(
                    text = stringResource(R.string.eliminar_evento_pregunta),
                    color = LumiColors.Dark,
                    fontWeight = FontWeight.Bold
                )
            },
            text = { Text(text = initial?.title.orEmpty(), color = LumiColors.Dark) },
            confirmButton = {
                TextButton(
                    enabled = !saving,
                    onClick = {
                        confirmDelete = false
                        onDelete()
                    }
                ) {
                    Text(
                        stringResource(R.string.eliminar),
                        color = androidx.compose.ui.graphics.Color(0xFFD32F2F),
                        fontWeight = FontWeight.Bold
                    )
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmDelete = false }) {
                    Text(stringResource(R.string.cancelar), color = LumiColors.Dark)
                }
            }
        )
    }

    when (timePickerTarget) {
        EventTimeTarget.START -> LumiTimePickerDialog(
            title = stringResource(R.string.hora_de_inicio_evento),
            initial = start,
            onDismiss = { timePickerTarget = null },
            onConfirm = {
                start = it
                error = null
                timePickerTarget = null
            }
        )

        EventTimeTarget.END -> LumiTimePickerDialog(
            title = stringResource(R.string.hora_de_fin_evento),
            initial = end,
            onDismiss = { timePickerTarget = null },
            onConfirm = {
                end = it
                error = null
                timePickerTarget = null
            }
        )

        null -> Unit
    }
}

private enum class EventTimeTarget { START, END }
