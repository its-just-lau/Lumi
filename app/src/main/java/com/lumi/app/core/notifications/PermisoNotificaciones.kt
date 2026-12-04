package com.lumi.app.core.notifications

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.ContextCompat
import com.lumi.app.core.storage.SessionState
import com.lumi.app.core.storage.SessionManager
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue

/**
 * Pide POST_NOTIFICATIONS una sola vez al entrar con sesión iniciada.
 * En Android 12 o anterior el permiso se concede al instalar.
 */
@Composable
fun PedirPermisoNotificaciones(sessionManager: SessionManager) {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return

    val context = LocalContext.current
    val estado by sessionManager.state.collectAsState()
    val launcher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { /* Si lo niega, la app sigue funcionando; los avisos no se muestran. */ }

    LaunchedEffect(estado) {
        if (estado !is SessionState.Authenticated) return@LaunchedEffect
        val concedido = ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.POST_NOTIFICATIONS
        ) == PackageManager.PERMISSION_GRANTED
        if (!concedido) launcher.launch(Manifest.permission.POST_NOTIFICATIONS)
    }
}