package com.lumi.app

import android.app.Application
import com.lumi.app.core.di.AppContainer
import com.lumi.app.core.notifications.NotificationChannels
import com.lumi.app.core.storage.SessionState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import java.time.ZoneId

class LumiApp : Application() {

    private val appScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
        com.lumi.app.core.i18n.AppText.init(this)
        com.lumi.app.core.storage.AvatarStore.init(this)
        NotificationChannels.create(this)

        // Cubre login, registro, Google y restauración de sesión al abrir.
        appScope.launch {
            container.sessionManager.state.collect { state ->
                if (state is SessionState.Authenticated) {
                    runCatching { container.pushRegistrar.registerCurrentDevice() }
                    // El cron interpreta la hora del recordatorio en esta zona.
                    runCatching { container.userRepository.syncTimeZone(ZoneId.systemDefault().id) }
                }
            }
        }
    }

    companion object {
        lateinit var container: AppContainer
            private set
    }
}
