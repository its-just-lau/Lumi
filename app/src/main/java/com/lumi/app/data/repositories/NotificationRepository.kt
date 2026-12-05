package com.lumi.app.data.repositories

import com.lumi.app.core.network.NotificationService
import com.lumi.app.data.models.NotificationSettings
import kotlinx.coroutines.CancellationException

/**
 * Ajustes de notificaciones del usuario.
 *
 * La fuente de verdad es el backend porque el cron de recordatorios corre allí;
 * guardar los interruptores solo en el dispositivo no cambiaría ningún envío.
 */
class NotificationRepository(
    private val notificationService: NotificationService
) {

    suspend fun getSettings(): Result<NotificationSettings> = safe {
        notificationService.getSettings()
    }

    suspend fun updateSettings(settings: NotificationSettings): Result<NotificationSettings> =
        safe { notificationService.updateSettings(settings) }

    private suspend fun <T> safe(block: suspend () -> T): Result<T> {
        return try {
            Result.success(block())
        } catch (exception: CancellationException) {
            throw exception
        } catch (exception: Exception) {
            Result.failure(exception)
        }
    }
}
