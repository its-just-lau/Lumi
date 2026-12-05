package com.lumi.app.core.network

import com.lumi.app.data.models.DeviceRegistrationRequest
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.POST
import retrofit2.http.Path

/** Endpoints de notificaciones del contrato (§ Notifications). */
interface NotificationService {

    @POST("notifications/devices")
    suspend fun registerDevice(
        @Body request: DeviceRegistrationRequest
    ): Response<Unit>

    @DELETE("notifications/devices/{deviceId}")
    suspend fun unregisterDevice(
        @Path("deviceId") deviceId: String
    ): Response<Unit>
}