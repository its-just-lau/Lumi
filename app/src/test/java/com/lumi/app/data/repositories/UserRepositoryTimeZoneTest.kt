package com.lumi.app.data.repositories

import com.lumi.app.core.network.UserService
import com.lumi.app.data.models.user.PreferencesResponse
import com.lumi.app.data.models.user.UpdateProfileRequest
import com.lumi.app.data.models.user.UserProfileResponse
import java.io.IOException
import kotlinx.coroutines.test.runTest
import okhttp3.Headers
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import retrofit2.Response

class UserRepositoryTimeZoneTest {

    private class FakeUserService : UserService {
        var profile = UserProfileResponse("1", "Ana", "ana@mail.com", "UTC", 3)
        var etag: String? = "\"3\""
        var updateStatus = 200
        var failWith: IOException? = null
        var lastIfMatch: String? = null
        var lastUpdate: UpdateProfileRequest? = null
        var updates = 0

        override suspend fun getProfile() = profile

        override suspend fun getProfileResponse(): Response<UserProfileResponse> {
            failWith?.let { throw it }
            val headers = Headers.Builder().apply { etag?.let { add("ETag", it) } }.build()
            return Response.success(profile, headers)
        }

        override suspend fun updateProfile(
            etag: String,
            body: UpdateProfileRequest
        ): Response<UserProfileResponse> {
            lastIfMatch = etag
            lastUpdate = body
            updates++
            if (updateStatus != 200) {
                return Response.error(
                    updateStatus,
                    "{}".toResponseBody("application/json".toMediaType())
                )
            }
            profile = profile.copy(
                name = body.name ?: profile.name,
                timeZone = body.timeZone ?: profile.timeZone,
                version = 4
            )
            return Response.success(profile, Headers.headersOf("ETag", "\"4\""))
        }

        override suspend fun deleteAccount(): Response<Unit> = Response.success(Unit)

        override suspend fun getPreferences() = PreferencesResponse()

        override suspend fun updatePreferences(body: PreferencesResponse) = body
    }

    private lateinit var service: FakeUserService
    private lateinit var repository: UserRepository

    @Before
    fun setUp() {
        service = FakeUserService()
        repository = UserRepository(service)
    }

    @Test
    fun actualizaLaZonaSiEsDistintaALaDelPerfil() = runTest {
        val result = repository.syncTimeZone("America/Mexico_City")

        assertTrue(result.getOrThrow())
        assertEquals("America/Mexico_City", service.lastUpdate?.timeZone)
        assertNull(service.lastUpdate?.name)
        assertEquals("\"3\"", service.lastIfMatch)
        assertEquals(1, service.updates)
    }

    @Test
    fun noActualizaSiLaZonaCoincide() = runTest {
        service.profile = service.profile.copy(timeZone = "America/Mexico_City")

        val result = repository.syncTimeZone("America/Mexico_City")

        assertFalse(result.getOrThrow())
        assertEquals(0, service.updates)
    }

    @Test
    fun sinEtagNiVersionNoIntentaActualizar() = runTest {
        service.etag = null
        service.profile = service.profile.copy(version = null)

        val result = repository.syncTimeZone("America/Mexico_City")

        assertFalse(result.getOrThrow())
        assertEquals(0, service.updates)
    }

    @Test
    fun unErrorDelServidorDevuelveFailure() = runTest {
        service.updateStatus = 500

        val result = repository.syncTimeZone("America/Mexico_City")

        assertTrue(result.isFailure)
    }

    @Test
    fun sinInternetDevuelveFailure() = runTest {
        service.failWith = IOException("sin red")

        val result = repository.syncTimeZone("America/Mexico_City")

        assertTrue(result.isFailure)
    }
}
