package com.lumi.app.features.settings

import com.lumi.app.core.network.NotificationService
import com.lumi.app.data.models.DeviceRegistrationRequest
import com.lumi.app.data.models.NotificationSettings
import com.lumi.app.data.repositories.NotificationRepository
import com.lumi.app.testutil.TestStrings
import java.io.IOException
import java.time.LocalTime
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import retrofit2.Response

@OptIn(ExperimentalCoroutinesApi::class)
class NotificationsViewModelTest {

    private class FakeNotificationService : NotificationService {
        var settings = NotificationSettings(
            studyReminder = true,
            taskDue = true,
            streakAtRisk = true,
            reminderTime = "20:00",
            streakReminderTime = "18:00",
            taskReminderTime = "08:00"
        )
        var failLoad: IOException? = null
        var failSave: IOException? = null
        var lastSaved: NotificationSettings? = null
        var saveCount = 0

        override suspend fun registerDevice(request: DeviceRegistrationRequest): Response<Unit> =
            Response.success(Unit)

        override suspend fun unregisterDevice(deviceId: String): Response<Unit> =
            Response.success(Unit)

        override suspend fun getSettings(): NotificationSettings {
            failLoad?.let { throw it }
            return settings
        }

        override suspend fun updateSettings(settings: NotificationSettings): NotificationSettings {
            failSave?.let { throw it }
            lastSaved = settings
            saveCount++
            this.settings = settings
            return settings
        }
    }

    private lateinit var service: FakeNotificationService
    private lateinit var viewModel: NotificationsViewModel

    @Before
    fun setUp() {
        TestStrings.install()
        Dispatchers.setMain(UnconfinedTestDispatcher())
        service = FakeNotificationService()
        viewModel = NotificationsViewModel(NotificationRepository(service))
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun cargaLosInterruptoresYLaHoraDelServidor() {
        service.settings = service.settings.copy(
            reminderTime = "07:15",
            streakReminderTime = "21:30",
            taskReminderTime = "09:00",
            taskDue = false
        )

        viewModel.load()

        val state = viewModel.state.value
        assertFalse(state.loading)
        assertTrue(state.ready)
        assertTrue(state.studyReminder)
        assertFalse(state.taskDue)
        assertEquals(LocalTime.of(7, 15), state.reminderTime)
        assertEquals(LocalTime.of(21, 30), state.streakReminderTime)
        assertEquals(LocalTime.of(9, 0), state.taskReminderTime)
    }

    @Test
    fun sinHoraUsaLaHoraPorDefecto() {
        service.settings = service.settings.copy(
            reminderTime = null,
            streakReminderTime = null,
            taskReminderTime = null
        )

        viewModel.load()

        assertEquals(HORA_RECORDATORIO_POR_DEFECTO, viewModel.state.value.reminderTime)
        assertEquals(HORA_RACHA_POR_DEFECTO, viewModel.state.value.streakReminderTime)
        assertEquals(HORA_TAREAS_POR_DEFECTO, viewModel.state.value.taskReminderTime)
    }

    @Test
    fun cambiaLaHoraYEnviaTodosLosAjustes() {
        viewModel.load()

        viewModel.setReminderTime(LocalTime.of(7, 30))

        val saved = service.lastSaved
        assertNotNull(saved)
        assertEquals("07:30", saved?.reminderTime)
        assertEquals("18:00", saved?.streakReminderTime)
        assertEquals("08:00", saved?.taskReminderTime)
        assertEquals(true, saved?.studyReminder)
        assertEquals(true, saved?.taskDue)
        assertEquals(true, saved?.streakAtRisk)
        assertEquals(LocalTime.of(7, 30), viewModel.state.value.reminderTime)
    }

    @Test
    fun cambiaLaHoraDeRachaYEnviaTodosLosAjustes() {
        viewModel.load()

        viewModel.setStreakReminderTime(LocalTime.of(21, 45))

        val saved = service.lastSaved
        assertNotNull(saved)
        assertEquals("21:45", saved?.streakReminderTime)
        assertEquals("20:00", saved?.reminderTime)
        assertEquals("08:00", saved?.taskReminderTime)
        assertEquals(LocalTime.of(21, 45), viewModel.state.value.streakReminderTime)
    }

    @Test
    fun cambiaLaHoraDeTareasYEnviaTodosLosAjustes() {
        viewModel.load()

        viewModel.setTaskReminderTime(LocalTime.of(9, 0))

        val saved = service.lastSaved
        assertNotNull(saved)
        assertEquals("09:00", saved?.taskReminderTime)
        assertEquals("20:00", saved?.reminderTime)
        assertEquals("18:00", saved?.streakReminderTime)
        assertEquals(LocalTime.of(9, 0), viewModel.state.value.taskReminderTime)
    }

    @Test
    fun apagarUnInterruptorLoGuardaEnElServidor() {
        viewModel.load()

        viewModel.setTaskDue(false)

        assertEquals(false, service.lastSaved?.taskDue)
        assertFalse(viewModel.state.value.taskDue)
        assertEquals(1, service.saveCount)
    }

    @Test
    fun siFallaElGuardadoVuelveAlEstadoConfirmado() {
        viewModel.load()
        service.failSave = IOException("sin red")

        viewModel.setStreakAtRisk(false)

        val state = viewModel.state.value
        assertTrue(state.streakAtRisk)
        assertFalse(state.saving)
        assertNotNull(state.message)
        assertEquals(LocalTime.of(18, 0), state.streakReminderTime)
    }

    @Test
    fun siFallaLaCargaNoQuedaListoYMuestraUnMensaje() {
        service.failLoad = IOException("sin red")

        viewModel.load()

        val state = viewModel.state.value
        assertFalse(state.loading)
        assertFalse(state.ready)
        assertNotNull(state.message)
    }

    @Test
    fun aceptaUnaHoraConSegundos() {
        val settings = NotificationSettings(
            true,
            true,
            true,
            "20:00:00",
            "21:30:00",
            "08:00:00"
        )

        assertEquals(LocalTime.of(20, 0), settings.horaLocal())
        assertEquals(LocalTime.of(21, 30), settings.horaRachaLocal())
        assertEquals(LocalTime.of(8, 0), settings.horaTareasLocal())
    }

    @Test
    fun consumirElMensajeLoLimpia() {
        service.failLoad = IOException("sin red")
        viewModel.load()

        viewModel.consumeMessage()

        assertNull(viewModel.state.value.message)
    }
}
