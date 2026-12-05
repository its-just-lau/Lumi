package com.lumi.app.core.notifications

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import com.lumi.app.R

object NotificationChannels {

    const val RECORDATORIOS = "recordatorios"

    fun create(context: Context) {
        val manager = context.getSystemService(NotificationManager::class.java)
        val channel = NotificationChannel(
            RECORDATORIOS,
            context.getString(R.string.canal_recordatorios_nombre),
            NotificationManager.IMPORTANCE_DEFAULT
        ).apply {
            description = context.getString(R.string.canal_recordatorios_descripcion)
        }
        manager.createNotificationChannel(channel)
    }
}