package com.lumi.app.core.notifications

import android.content.Context
import com.google.firebase.messaging.FirebaseMessaging
import com.lumi.app.core.network.NotificationService
import com.lumi.app.data.models.DeviceRegistrationRequest
import kotlinx.coroutines.tasks.await
import retrofit2.HttpException

/**
 * Mantiene sincronizado el token FCM del teléfono con el backend.
 * Nunca lanza: un fallo de FCM no debe romper el login ni el cierre de sesión.
 */
class PushRegistrar(
    private val notificationService: NotificationService,
    private val deviceIdStore: DeviceIdStore,
    private val appContext: Context
) {

    suspend fun registerCurrentDevice(token: String? = null) {
        val fcmToken = token ?: FirebaseMessaging.getInstance().token.await()
        val locale = appContext.resources.configuration.locales[0].language

        val response = notificationService.registerDevice(
            DeviceRegistrationRequest(
                deviceId = deviceIdStore.deviceId(),
                fcmToken = fcmToken,
                platform = "android",
                locale = locale
            )
        )
        if (!response.isSuccessful) throw HttpException(response)
    }

    /** Debe llamarse antes de borrar los tokens: la ruta exige sesión. */
    suspend fun unregisterCurrentDevice() {
        notificationService.unregisterDevice(deviceIdStore.deviceId())
    }
}