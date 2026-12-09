package com.lumi.app.core.storage

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue

/**
 * Avatar elegido en este dispositivo. Se guarda localmente para que Inicio y
 * Perfil lo muestren al instante y se conserve aunque el servidor no lo
 * devuelva; el servidor también se actualiza cuando puede.
 */
object AvatarStore {
    private const val PREFS = "lumi_avatar"
    private const val KEY = "selected"

    private var appContext: Context? = null

    /** Observable desde Compose: cambia en cuanto se elige un avatar. */
    var selected by mutableStateOf<String?>(null)
        private set

    fun init(context: Context) {
        appContext = context.applicationContext
        selected = appContext
            ?.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            ?.getString(KEY, null)
    }

    fun set(code: String) {
        selected = code
        appContext
            ?.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            ?.edit()?.putString(KEY, code)?.apply()
    }
}
