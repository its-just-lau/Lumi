package com.lumi.app.core.components

import android.view.ViewGroup
import android.widget.NumberPicker
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.lumi.app.R
import com.lumi.app.ui.theme.LumiColors
import java.time.LocalTime
import java.util.Locale

/** Minutos entre los que se puede elegir: el cron de avisos corre cada 5 minutos. */
const val MINUTOS_ENTRE_OPCIONES = 5

/**
 * Selector de hora de Lumi para los avisos.
 *
 * Siempre muestra 12 horas con a. m./p. m. y minutos en intervalos de 5, porque
 * el cron de recordatorios corre cada 5 minutos: una hora como las 14:27 no se
 * cumpliría nunca a tiempo.
 */
@Composable
fun LumiTimePickerDialog(
    title: String,
    initial: LocalTime,
    onDismiss: () -> Unit,
    onConfirm: (LocalTime) -> Unit
) {
    val ajustada = remember(initial) { redondearACinco(initial) }
    val (horaInicial12, esTardeInicial) = horaDeDoce(ajustada)
    var hora12 by remember(initial) { mutableIntStateOf(horaInicial12) }
    var minuto by remember(initial) { mutableIntStateOf(ajustada.minute) }
    var esTarde by remember(initial) { mutableStateOf(esTardeInicial) }

    val horas = remember { (1..12).map { it.toString() } }
    val minutos = remember {
        (0 until 60 step MINUTOS_ENTRE_OPCIONES).map { String.format(Locale.ROOT, "%02d", it) }
    }
    val opcionesAmPm = listOf(
        stringResource(R.string.antes_del_mediodia),
        stringResource(R.string.despues_del_mediodia)
    )

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = LumiColors.White,
        title = {
            Text(text = title, fontWeight = FontWeight.Bold, color = LumiColors.Dark)
        },
        text = {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                SelectorDeValores(
                    values = horas,
                    selectedIndex = hora12 - 1,
                    onSelected = { hora12 = it + 1 },
                    modifier = Modifier.weight(1f)
                )
                SelectorDeValores(
                    values = minutos,
                    selectedIndex = minuto / MINUTOS_ENTRE_OPCIONES,
                    onSelected = { minuto = it * MINUTOS_ENTRE_OPCIONES },
                    modifier = Modifier.weight(1f)
                )
                SelectorDeValores(
                    values = opcionesAmPm,
                    selectedIndex = if (esTarde) 1 else 0,
                    onSelected = { esTarde = it == 1 },
                    modifier = Modifier.weight(1.4f)
                )
            }
        },
        confirmButton = {
            TextButton(onClick = { onConfirm(horaDeVeinticuatro(hora12, minuto, esTarde)) }) {
                Text(stringResource(R.string.confirmar_hora), color = LumiColors.YellowStrong)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.cancelar), color = LumiColors.Dark)
            }
        }
    )
}

/** Rueda de valores que envuelve al llegar al final, como un reloj. */
@Composable
private fun SelectorDeValores(
    values: List<String>,
    selectedIndex: Int,
    onSelected: (Int) -> Unit,
    modifier: Modifier = Modifier
) {
    // `rememberUpdatedState` evita que el listener conserve un callback viejo.
    val actual = rememberUpdatedState(onSelected)
    AndroidView(
        modifier = modifier.height(150.dp),
        factory = { context ->
            NumberPicker(context).apply {
                wrapSelectorWheel = true
                descendantFocusability = ViewGroup.FOCUS_BLOCK_DESCENDANTS
                setOnValueChangedListener { _, _, newValue -> actual.value(newValue) }
            }
        },
        update = { picker ->
            picker.minValue = 0
            picker.maxValue = values.lastIndex
            val displayed = values.toTypedArray()
            if (picker.displayedValues?.contentEquals(displayed) != true) {
                picker.displayedValues = displayed
            }
            if (picker.value != selectedIndex) {
                picker.value = selectedIndex
            }
        }
    )
}

/** Baja la hora al múltiplo de 5 anterior: las 14:27 se muestran como 14:25. */
internal fun redondearACinco(hora: LocalTime): LocalTime {
    val limpia = hora.withSecond(0).withNano(0)
    return limpia.minusMinutes((limpia.minute % MINUTOS_ENTRE_OPCIONES).toLong())
}

/** Hora de 24 h al par (1..12, esTarde) que entiende el reloj de 12 horas. */
internal fun horaDeDoce(hora: LocalTime): Pair<Int, Boolean> {
    val esTarde = hora.hour >= 12
    val h12 = hora.hour % 12
    return (if (h12 == 0) 12 else h12) to esTarde
}

/** Vuelve al formato de 24 h: las 12 a. m. son las 0 y las 12 p. m. son las 12. */
internal fun horaDeVeinticuatro(hora12: Int, minuto: Int, esTarde: Boolean): LocalTime {
    val base = hora12 % 12
    return LocalTime.of(if (esTarde) base + 12 else base, minuto)
}
