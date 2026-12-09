package com.lumi.app.data.repositories

import com.lumi.app.core.network.GoogleCalendarService
import com.lumi.app.data.models.calendar.GoogleEvent
import com.lumi.app.data.models.calendar.GoogleEventInput
import kotlinx.coroutines.CancellationException
import com.lumi.app.data.models.calendar.GoogleEventTime
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import retrofit2.HttpException

class GoogleCalendarRepository(
    private val service: GoogleCalendarService
) {

    suspend fun listEvents(
        accessToken: String,
        timeMin: String,
        timeMax: String
    ): Result<List<GoogleEvent>> {
        return safeCall {
            service.listEvents("Bearer $accessToken", timeMin, timeMax).items.orEmpty()
        }
    }

    suspend fun createEvent(
        accessToken: String,
        event: GoogleEventInput
    ): Result<GoogleEvent> {
        return safeCall { service.insertEvent("Bearer $accessToken", event) }
    }

    suspend fun updateEvent(
        accessToken: String,
        eventId: String,
        event: GoogleEventInput
    ): Result<GoogleEvent> {
        return safeCall { service.updateEvent("Bearer $accessToken", eventId, event.toPatchBody()) }
    }

    suspend fun deleteEvent(accessToken: String, eventId: String): Result<Unit> {
        return safeCall {
            val response = service.deleteEvent("Bearer $accessToken", eventId)
            if (!response.isSuccessful && response.code() != 410) {
                throw HttpException(response)
            }
        }
    }
    private fun GoogleEventInput.toPatchBody(): RequestBody {
        fun time(t: GoogleEventTime) = JSONObject()
            .put("date", t.date ?: JSONObject.NULL)
            .put("dateTime", t.dateTime ?: JSONObject.NULL)
            .put("timeZone", t.timeZone ?: JSONObject.NULL)

        return JSONObject()
            .put("summary", summary)
            .put("description", description ?: "")
            .put("start", time(start))
            .put("end", time(end))
            .toString()
            .toRequestBody("application/json; charset=utf-8".toMediaType())
    }

    private suspend fun <T> safeCall(block: suspend () -> T): Result<T> {
        return try {
            Result.success(block())
        } catch (exception: CancellationException) {
            throw exception
        } catch (exception: Exception) {
            Result.failure(exception)
        }
    }
}
