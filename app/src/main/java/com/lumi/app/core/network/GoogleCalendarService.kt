package com.lumi.app.core.network

import com.lumi.app.data.models.calendar.GoogleEvent
import com.lumi.app.data.models.calendar.GoogleEventInput
import com.lumi.app.data.models.calendar.GoogleEventsResponse
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.Query
import okhttp3.RequestBody
import retrofit2.Response
import retrofit2.http.DELETE
import retrofit2.http.PATCH
import retrofit2.http.Path

/**
 * API REST de Google Calendar v3. Usa su propio Retrofit (sin el interceptor de Lumi)
 * para que los tokens de Lumi nunca se envíen a Google.
 */
interface GoogleCalendarService {

    @GET("calendars/primary/events")
    suspend fun listEvents(
        @Header("Authorization") authorization: String,
        @Query("timeMin") timeMin: String,
        @Query("timeMax") timeMax: String,
        @Query("singleEvents") singleEvents: Boolean = true,
        @Query("orderBy") orderBy: String = "startTime",
        @Query("maxResults") maxResults: Int = 250
    ): GoogleEventsResponse

    @POST("calendars/primary/events")
    suspend fun insertEvent(
        @Header("Authorization") authorization: String,
        @Body event: GoogleEventInput
    ): GoogleEvent

    // PATCH: solo cambia los campos enviados (el cuerpo va como JSON para poder mandar nulls explícitos)
    @PATCH("calendars/primary/events/{eventId}")
    suspend fun updateEvent(
        @Header("Authorization") authorization: String,
        @Path("eventId") eventId: String,
        @Body body: RequestBody
    ): GoogleEvent

    @DELETE("calendars/primary/events/{eventId}")
    suspend fun deleteEvent(
        @Header("Authorization") authorization: String,
        @Path("eventId") eventId: String
    ): Response<Unit>
}
