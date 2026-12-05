package com.lumi.app.core.notifications

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import java.util.UUID

private val Context.deviceDataStore by preferencesDataStore(name = "lumi_device")

/**
 * Identificador del dispositivo para el backend. Se genera una vez y se
 * conserva entre sesiones; el token FCM cambia, este no.
 */
class DeviceIdStore(private val context: Context) {

    private val key = stringPreferencesKey("device_id")

    suspend fun deviceId(): String {
        var id = ""
        context.deviceDataStore.edit { preferences ->
            id = preferences[key] ?: UUID.randomUUID().toString()
            preferences[key] = id
        }
        return id
    }
}