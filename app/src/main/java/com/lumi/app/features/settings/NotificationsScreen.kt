package com.lumi.app.features.settings

import android.Manifest
import android.content.Context
import android.os.Build
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.edit
import androidx.lifecycle.viewmodel.compose.viewModel
import com.lumi.app.LumiApp
import com.lumi.app.R
import com.lumi.app.core.components.LumiButton
import com.lumi.app.core.components.LumiTimePickerDialog
import com.lumi.app.core.notifications.NotificationPrefs
import com.lumi.app.core.notifications.intentAjustesNotificaciones
import com.lumi.app.core.notifications.notificacionesPermitidas
import com.lumi.app.mascot.LumiAnimations
import com.lumi.app.mascot.MascotImage
import com.lumi.app.ui.theme.LumiColors

/**
 * Ajustes de notificaciones conectados al backend.
 *
 * Los interruptores y la hora se guardan en la cuenta porque el cron de
 * recordatorios corre en el servidor: guardarlos solo en el dispositivo no
 * cambiaría ningún envío.
 */
@Composable
fun NotificationsScreen(onBack: () -> Unit) {
    val context = LocalContext.current
    val viewModel: NotificationsViewModel = viewModel(
        factory = NotificationsViewModelFactory(LumiApp.container.notificationRepository)
    )
    val state by viewModel.state.collectAsState()

    LaunchedEffect(Unit) { viewModel.load() }

    LaunchedEffect(state.message) {
        state.message?.let {
            Toast.makeText(context, it, Toast.LENGTH_SHORT).show()
            viewModel.consumeMessage()
        }
    }

    var permisoConcedido by remember { mutableStateOf(notificacionesPermitidas(context)) }
    val prefs = remember {
        context.getSharedPreferences(NotificationPrefs.NAME, Context.MODE_PRIVATE)
    }
    var permisoPedido by remember {
        mutableStateOf(prefs.getBoolean(NotificationPrefs.KEY_PERMISO_PEDIDO, false))
    }

    // Qué hora se está editando; el diálogo se dibuja al final de la pantalla.
    var editandoHora by remember { mutableStateOf<AvisoConHora?>(null) }

    val pedirPermiso = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { concedido ->
        permisoConcedido = concedido
        permisoPedido = true
        prefs.edit { putBoolean(NotificationPrefs.KEY_PERMISO_PEDIDO, true) }
    }

    val abrirAjustes = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) {
        permisoConcedido = notificacionesPermitidas(context)
    }

    SettingsScaffold(title = stringResource(R.string.notificaciones), onBack = onBack) {
        MascotImage(LumiAnimations.SLEEPING, 150.dp, centered = true)

        if (!permisoConcedido && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            SettingsSectionTitle(stringResource(R.string.permiso_de_notificaciones))
            SettingsGroup {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Text(
                        text = stringResource(R.string.las_notificaciones_estan_bloqueadas),
                        fontSize = 13.sp,
                        lineHeight = 18.sp,
                        color = LumiColors.Dark.copy(alpha = 0.7f)
                    )
                    LumiButton(
                        text = stringResource(
                            if (permisoPedido) {
                                R.string.abrir_ajustes_del_sistema
                            } else {
                                R.string.permitir_notificaciones
                            }
                        ),
                        onClick = {
                            if (permisoPedido) {
                                abrirAjustes.launch(intentAjustesNotificaciones(context))
                            } else {
                                pedirPermiso.launch(Manifest.permission.POST_NOTIFICATIONS)
                            }
                        }
                    )
                }
            }
        }

        SettingsSectionTitle(stringResource(R.string.avisos))

        when {
            state.loading -> {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 24.dp),
                    contentAlignment = Alignment.Center
                ) {
                    CircularProgressIndicator(color = LumiColors.YellowStrong)
                }
            }

            !state.ready -> {
                SettingsGroup {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Text(
                            text = stringResource(R.string.no_se_pudieron_cargar_los_ajustes),
                            fontSize = 13.sp,
                            lineHeight = 18.sp,
                            color = LumiColors.Dark.copy(alpha = 0.7f)
                        )
                        LumiButton(
                            text = stringResource(R.string.reintentar),
                            onClick = { viewModel.load() }
                        )
                    }
                }
            }

            else -> {
                SettingsGroup {
                    NotificationSwitchRow(
                        title = stringResource(R.string.recordatorio_de_estudio),
                        subtitle = stringResource(R.string.un_aviso_diario_para_sentarte),
                        checked = state.studyReminder,
                        enabled = !state.saving,
                        onCheckedChange = viewModel::setStudyReminder,
                        showDivider = true
                    )
                    if (state.studyReminder) {
                        NotificationTimeRow(
                            title = stringResource(R.string.hora_del_recordatorio),
                            value = state.reminderTime.format(FORMATO_HORA_VISIBLE),
                            enabled = !state.saving,
                            onClick = { editandoHora = AvisoConHora.ESTUDIO }
                        )
                    }
                    NotificationSwitchRow(
                        title = stringResource(R.string.tareas_por_vencer),
                        subtitle = stringResource(R.string.te_avisamos_antes_de_la),
                        checked = state.taskDue,
                        enabled = !state.saving,
                        onCheckedChange = viewModel::setTaskDue,
                        showDivider = true
                    )
                    if (state.taskDue) {
                        NotificationTimeRow(
                            title = stringResource(R.string.hora_de_tareas_pendientes),
                            value = state.taskReminderTime.format(FORMATO_HORA_VISIBLE),
                            enabled = !state.saving,
                            onClick = { editandoHora = AvisoConHora.TAREAS },
                            showDivider = true
                        )
                    }
                    NotificationSwitchRow(
                        title = stringResource(R.string.racha_en_peligro),
                        subtitle = stringResource(R.string.si_aun_no_estudias_hoy),
                        checked = state.streakAtRisk,
                        enabled = !state.saving,
                        onCheckedChange = viewModel::setStreakAtRisk,
                        showDivider = state.streakAtRisk
                    )
                    if (state.streakAtRisk) {
                        NotificationTimeRow(
                            title = stringResource(R.string.hora_del_aviso_de_racha),
                            value = state.streakReminderTime.format(FORMATO_HORA_VISIBLE),
                            enabled = !state.saving,
                            onClick = { editandoHora = AvisoConHora.RACHA },
                            showDivider = false
                        )
                    }
                }

                if (state.studyReminder || state.taskDue || state.streakAtRisk) {
                    Text(
                        text = stringResource(R.string.el_aviso_llega_en_la_siguiente),
                        modifier = Modifier.padding(horizontal = 4.dp),
                        fontSize = 12.sp,
                        lineHeight = 17.sp,
                        color = LumiColors.Dark.copy(alpha = 0.6f)
                    )
                }
            }
        }

        when (editandoHora) {
            AvisoConHora.ESTUDIO -> LumiTimePickerDialog(
                title = stringResource(R.string.hora_del_recordatorio),
                initial = state.reminderTime,
                onDismiss = { editandoHora = null },
                onConfirm = { hora ->
                    editandoHora = null
                    viewModel.setReminderTime(hora)
                }
            )

            AvisoConHora.RACHA -> LumiTimePickerDialog(
                title = stringResource(R.string.hora_del_aviso_de_racha),
                initial = state.streakReminderTime,
                onDismiss = { editandoHora = null },
                onConfirm = { hora ->
                    editandoHora = null
                    viewModel.setStreakReminderTime(hora)
                }
            )

            AvisoConHora.TAREAS -> LumiTimePickerDialog(
                title = stringResource(R.string.hora_de_tareas_pendientes),
                initial = state.taskReminderTime,
                onDismiss = { editandoHora = null },
                onConfirm = { hora ->
                    editandoHora = null
                    viewModel.setTaskReminderTime(hora)
                }
            )

            null -> Unit
        }

        Text(
            text = stringResource(R.string.notifications_footer),
            modifier = Modifier.padding(horizontal = 4.dp),
            fontSize = 12.sp,
            lineHeight = 17.sp,
            color = LumiColors.Dark.copy(alpha = 0.6f)
        )
    }
}

@Composable
private fun NotificationSwitchRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    enabled: Boolean,
    onCheckedChange: (Boolean) -> Unit,
    showDivider: Boolean
) {
    Column {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = title,
                    fontSize = 16.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = LumiColors.Dark
                )
                Text(
                    text = subtitle,
                    fontSize = 12.sp,
                    lineHeight = 16.sp,
                    color = LumiColors.Dark.copy(alpha = 0.6f)
                )
            }
            Switch(
                checked = checked,
                enabled = enabled,
                onCheckedChange = onCheckedChange,
                colors = SwitchDefaults.colors(
                    checkedThumbColor = LumiColors.Dark,
                    checkedTrackColor = LumiColors.Yellow,
                    uncheckedThumbColor = LumiColors.White,
                    uncheckedTrackColor = LumiColors.WarmGray
                )
            )
        }
        if (showDivider) {
            HorizontalDivider(color = LumiColors.WarmGray)
        }
    }
}

@Composable
private fun NotificationTimeRow(
    title: String,
    value: String,
    enabled: Boolean,
    onClick: () -> Unit,
    showDivider: Boolean = true
) {
    Column {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clickable(enabled = enabled, onClick = onClick)
                .padding(horizontal = 16.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = title,
                modifier = Modifier.weight(1f),
                fontSize = 15.sp,
                fontWeight = FontWeight.SemiBold,
                color = if (enabled) LumiColors.Dark else LumiColors.Dark.copy(alpha = 0.4f)
            )
            Text(
                text = value,
                fontSize = 15.sp,
                fontWeight = FontWeight.Bold,
                color = if (enabled) {
                    LumiColors.YellowStrong
                } else {
                    LumiColors.Dark.copy(alpha = 0.4f)
                }
            )
        }
        if (showDivider) {
            HorizontalDivider(color = LumiColors.WarmGray)
        }
    }
}

/** Aviso cuya hora se está editando en el diálogo. */
private enum class AvisoConHora { ESTUDIO, TAREAS, RACHA }
