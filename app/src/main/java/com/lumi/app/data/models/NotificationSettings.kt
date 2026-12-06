package com.lumi.app.data.models

/**
 * Ajustes de notificaciones del contrato (§ Notifications).
 *
 * Los tres interruptores son obligatorios al guardar, como en `openapi.yaml`.
 * `reminderTime` es la hora local `HH:mm` del recordatorio de estudio y
 * `streakReminderTime` y `taskReminderTime` las de racha y tareas; si son
 * nulas, el backend conserva la hora que ya tenía el usuario.
 */
data class NotificationSettings(
    val studyReminder: Boolean,
    val taskDue: Boolean,
    val streakAtRisk: Boolean,
    val reminderTime: String? = null,
    val streakReminderTime: String? = null,
    val taskReminderTime: String? = null
)
