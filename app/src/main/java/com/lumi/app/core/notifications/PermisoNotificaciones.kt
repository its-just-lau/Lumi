package com.lumi.app.core.notifications

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.ContextCompat
import androidx.core.content.edit
import com.lumi.app.core.storage.SessionManager
import com.lumi.app.core.storage.SessionState

/** Claves locales de notificaciones. No son secretos ni datos de la cuenta. */
object NotificationPrefs {
    const val NAME = "lumi_notifications"
    const val KEY_PERMISO_PEDIDO = "permiso_pedido"
}

/**
 * En Android 13 (TIRAMISU) el permiso se pide en tiempo de ejecución.
 * En Android 12 o anterior se concede al instalar, así que siempre es true.
 */
fun notificacionesPermitidas(context: Context): Boolean {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return true
    return ContextCompat.checkSelfPermission(
        context,
        Manifest.permission.POST_NOTIFICATIONS
    ) == PackageManager.PERMISSION_GRANTED
}

/** Abre los ajustes de notificaciones de la app, para cuando el permiso ya se negó. */
fun intentAjustesNotificaciones(context: Context): Intent =
    Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
        .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName)

/**
 * Pide POST_NOTIFICATIONS una sola vez al entrar con sesión iniciada.
 * Si el usuario lo niega, la pantalla de Notificaciones ofrece el botón para
 * volver a pedirlo o abrir los ajustes del sistema.
 */
@Composable
fun PedirPermisoNotificaciones(sessionManager: SessionManager) {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return

    val context = LocalContext.current
    val estado by sessionManager.state.collectAsState()
    val prefs = remember {
        context.getSharedPreferences(NotificationPrefs.NAME, Context.MODE_PRIVATE)
    }
    val launcher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { /* Si lo niega, la app sigue funcionando; los avisos no se muestran. */ }

    LaunchedEffect(estado) {
        if (estado !is SessionState.Authenticated) return@LaunchedEffect
        if (notificacionesPermitidas(context)) return@LaunchedEffect
        if (prefs.getBoolean(NotificationPrefs.KEY_PERMISO_PEDIDO, false)) return@LaunchedEffect
        prefs.edit { putBoolean(NotificationPrefs.KEY_PERMISO_PEDIDO, true) }
        launcher.launch(Manifest.permission.POST_NOTIFICATIONS)
    }
}
