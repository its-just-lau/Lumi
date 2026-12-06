package com.lumi.app.features.settings

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.lumi.app.core.network.toUserMessage
import com.lumi.app.data.models.NotificationSettings
import com.lumi.app.data.repositories.NotificationRepository
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/** Hora por defecto del recordatorio de estudio; coincide con el backend. */
val HORA_RECORDATORIO_POR_DEFECTO: LocalTime = LocalTime.of(20, 0)

/** Hora por defecto del aviso de racha; coincide con el backend. */
val HORA_RACHA_POR_DEFECTO: LocalTime = LocalTime.of(18, 0)

/** Hora por defecto del aviso de tareas; coincide con el backend. */
val HORA_TAREAS_POR_DEFECTO: LocalTime = LocalTime.of(8, 0)

/** Formato `HH:mm` que exige el contrato para las horas. */
val FORMATO_HORA_RECORDATORIO: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")

/** Formato de 12 horas que se muestra en pantalla; el contrato sigue usando `HH:mm`. */
val FORMATO_HORA_VISIBLE: DateTimeFormatter =
    DateTimeFormatter.ofPattern("h:mm a", Locale.getDefault())

data class NotificationsUiState(
    val loading: Boolean = true,
    /** Se pone en true cuando el servidor ya entregó los ajustes. */
    val ready: Boolean = false,
    val saving: Boolean = false,
    val studyReminder: Boolean = true,
    val taskDue: Boolean = true,
    val streakAtRisk: Boolean = true,
    val reminderTime: LocalTime = HORA_RECORDATORIO_POR_DEFECTO,
    val streakReminderTime: LocalTime = HORA_RACHA_POR_DEFECTO,
    val taskReminderTime: LocalTime = HORA_TAREAS_POR_DEFECTO,
    val message: String? = null
)

/**
 * Ajustes de notificaciones contra el backend.
 *
 * El cron de recordatorios corre en el servidor, así que los interruptores y la
 * hora solo tienen efecto si se guardan allí. Los cambios se aplican de forma
 * optimista y se revierten si el guardado falla.
 */
class NotificationsViewModel(
    private val notificationRepository: NotificationRepository
) : ViewModel() {

    private val _state = MutableStateFlow(NotificationsUiState())
    val state: StateFlow<NotificationsUiState> = _state.asStateFlow()

    /** Último estado confirmado por el servidor; sirve para revertir un guardado fallido. */
    private var confirmed: NotificationSettings? = null

    /** Serializa los guardados para que dos cambios rápidos no se pisen. */
    private val saveMutex = Mutex()

    fun load() {
        viewModelScope.launch {
            _state.value = _state.value.copy(loading = true)
            notificationRepository.getSettings()
                .onSuccess { settings ->
                    confirmed = settings
                    _state.value = _state.value.copy(
                        loading = false,
                        ready = true,
                        studyReminder = settings.studyReminder,
                        taskDue = settings.taskDue,
                        streakAtRisk = settings.streakAtRisk,
                        reminderTime = settings.horaLocal() ?: HORA_RECORDATORIO_POR_DEFECTO,
                        streakReminderTime = settings.horaRachaLocal() ?: HORA_RACHA_POR_DEFECTO,
                        taskReminderTime = settings.horaTareasLocal() ?: HORA_TAREAS_POR_DEFECTO
                    )
                }
                .onFailure { error ->
                    _state.value = _state.value.copy(
                        loading = false,
                        ready = false,
                        message = error.toUserMessage()
                    )
                }
        }
    }

    fun setStudyReminder(enabled: Boolean) = update { it.copy(studyReminder = enabled) }

    fun setTaskDue(enabled: Boolean) = update { it.copy(taskDue = enabled) }

    fun setStreakAtRisk(enabled: Boolean) = update { it.copy(streakAtRisk = enabled) }

    fun setReminderTime(time: LocalTime) {
        if (time == _state.value.reminderTime) return
        update { it.copy(reminderTime = time) }
    }

    fun setStreakReminderTime(time: LocalTime) {
        if (time == _state.value.streakReminderTime) return
        update { it.copy(streakReminderTime = time) }
    }

    fun setTaskReminderTime(time: LocalTime) {
        if (time == _state.value.taskReminderTime) return
        update { it.copy(taskReminderTime = time) }
    }

    fun consumeMessage() {
        _state.value = _state.value.copy(message = null)
    }

    private fun update(transform: (NotificationsUiState) -> NotificationsUiState) {
        if (!_state.value.ready) return
        _state.value = transform(_state.value)
        save()
    }

    private fun save() {
        viewModelScope.launch {
            saveMutex.withLock {
                val snapshot = _state.value
                _state.value = _state.value.copy(saving = true)
                val payload = NotificationSettings(
                    studyReminder = snapshot.studyReminder,
                    taskDue = snapshot.taskDue,
                    streakAtRisk = snapshot.streakAtRisk,
                    reminderTime = snapshot.reminderTime.format(FORMATO_HORA_RECORDATORIO),
                    streakReminderTime = snapshot.streakReminderTime
                        .format(FORMATO_HORA_RECORDATORIO),
                    taskReminderTime = snapshot.taskReminderTime
                        .format(FORMATO_HORA_RECORDATORIO)
                )
                notificationRepository.updateSettings(payload)
                    .onSuccess { saved ->
                        confirmed = saved
                        _state.value = _state.value.copy(saving = false)
                    }
                    .onFailure { error ->
                        val previous = confirmed
                        _state.value = _state.value.copy(
                            saving = false,
                            studyReminder = previous?.studyReminder ?: true,
                            taskDue = previous?.taskDue ?: true,
                            streakAtRisk = previous?.streakAtRisk ?: true,
                            reminderTime = previous?.horaLocal()
                                ?: HORA_RECORDATORIO_POR_DEFECTO,
                            streakReminderTime = previous?.horaRachaLocal()
                                ?: HORA_RACHA_POR_DEFECTO,
                            taskReminderTime = previous?.horaTareasLocal()
                                ?: HORA_TAREAS_POR_DEFECTO,
                            message = error.toUserMessage()
                        )
                    }
            }
        }
    }
}

/** El contrato devuelve `HH:mm`; se tolera también una hora con segundos. */
internal fun NotificationSettings.horaLocal(): LocalTime? = parseHora(reminderTime)

/** Hora del aviso de racha; mismo formato que `reminderTime`. */
internal fun NotificationSettings.horaRachaLocal(): LocalTime? = parseHora(streakReminderTime)

/** Hora del aviso de tareas; mismo formato que `reminderTime`. */
internal fun NotificationSettings.horaTareasLocal(): LocalTime? = parseHora(taskReminderTime)

private fun parseHora(value: String?): LocalTime? {
    val text = value?.trim().orEmpty()
    if (text.isEmpty()) return null
    return runCatching { LocalTime.parse(text) }.getOrNull()
}

class NotificationsViewModelFactory(
    private val notificationRepository: NotificationRepository
) : ViewModelProvider.Factory {

    @Suppress("UNCHECKED_CAST")
    override fun <T : ViewModel> create(modelClass: Class<T>): T {
        if (modelClass.isAssignableFrom(NotificationsViewModel::class.java)) {
            return NotificationsViewModel(notificationRepository) as T
        }

        throw IllegalArgumentException("ViewModel desconocido: ${modelClass.name}")
    }
}
