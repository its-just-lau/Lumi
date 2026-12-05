package com.lumi.app.data.models

/** Cuerpo de POST /notifications/devices (esquema DeviceRegistration). */
data class DeviceRegistrationRequest(
    val deviceId: String,
    val fcmToken: String,
    val platform: String = "android",
    val locale: String? = null
)