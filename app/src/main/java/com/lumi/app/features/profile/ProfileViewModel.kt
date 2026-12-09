package com.lumi.app.features.profile

import com.lumi.app.features.store.avatarCodeFor
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.lumi.app.data.repositories.ProgressRepository
import com.lumi.app.data.repositories.SubjectRepository
import com.lumi.app.data.repositories.TaskRepository
import com.lumi.app.data.repositories.UserRepository
import com.lumi.app.data.repositories.StoreRepository
import com.lumi.app.features.tasks.isCompleted
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class ProfileData(
    val name: String = "",
    val email: String = "",
    val avatarId: String = "avatar_default",
    val streakDays: Int = 0,
    val totalXp: Int = 0,
    val gems: Int = 0,
    val activeSubjects: Int = 0,
    val studyHours: Int = 0,
    val completedLessons: Int = 0,
    val completedTasks: Int = 0,
    val ownedAvatarCodes: Set<String> = setOf("avatar_default"),
    // Minutos estudiados en cada uno de los últimos 7 días
    val weeklyMinutes: List<Int> = List(7) { 0 }
)

private const val DEFAULT_AVATAR_CODE = "avatar_default"

class ProfileViewModel(
    private val userRepository: UserRepository,
    private val progressRepository: ProgressRepository,
    private val subjectRepository: SubjectRepository,
    private val taskRepository: TaskRepository,
    private val storeRepository: StoreRepository
) : ViewModel() {

    private val _data = MutableStateFlow(ProfileData())
    val data: StateFlow<ProfileData> = _data.asStateFlow()

    /** Cada bloque se carga por separado: si uno falla, el resto sigue mostrándose. */
    fun load() {
        viewModelScope.launch {
            userRepository.getProfile().onSuccess { user ->
                _data.value = _data.value.copy(
                    name = user.name,
                    email = user.email,
                    avatarId = com.lumi.app.core.storage.AvatarStore.selected
                        ?: user.avatarId ?: DEFAULT_AVATAR_CODE
                )
            }
        }

        viewModelScope.launch {
            progressRepository.getWallet().onSuccess { wallet ->
                _data.value = _data.value.copy(totalXp = wallet.xp, gems = wallet.gems)
            }
            progressRepository.getStreak().onSuccess { streak ->
                _data.value = _data.value.copy(streakDays = streak.current)
            }
            progressRepository.getOverview().onSuccess { overview ->
                _data.value = _data.value.copy(
                    studyHours = overview.studyMinutes / 60,
                    completedLessons = overview.completedLessons
                )
            }
            progressRepository.getWeekly().onSuccess { weekly ->
                val padded = List((7 - weekly.dailyMinutes.size).coerceAtLeast(0)) { 0 } +
                        weekly.dailyMinutes
                _data.value = _data.value.copy(weeklyMinutes = padded)
            }
        }

        viewModelScope.launch {
            subjectRepository.getAllSubjects().onSuccess { subjects ->
                _data.value = _data.value.copy(
                    activeSubjects = subjects.count {
                        it.deletedAt == null && it.status == "active"
                    }
                )
            }
        }

        viewModelScope.launch {
            taskRepository.getAllTasks().onSuccess { tasks ->
                _data.value = _data.value.copy(
                    completedTasks = tasks.count { it.deletedAt == null && it.isCompleted() }
                )
            }
        }

        viewModelScope.launch {
            val itemsById = storeRepository.getItems()
                .getOrElse { emptyList() }
                .associateBy { it.id }
            val codes = storeRepository.getInventory()
                .getOrElse { emptyList() }
                .filter { it.quantity > 0 }
                .mapNotNull { owned ->
                    owned.code?.takeIf { it.startsWith("avatar_") }
                        ?: com.lumi.app.features.store.avatarCodeForId(owned.itemId)
                        ?: itemsById[owned.itemId]?.let { avatarCodeFor(it) }
                }
                .toSet() + "avatar_default"
            _data.value = _data.value.copy(ownedAvatarCodes = codes)
        }
    }

    fun setAvatar(code: String) {
        // Se guarda en el dispositivo y se refleja al instante en Inicio y Perfil
        com.lumi.app.core.storage.AvatarStore.set(code)
        _data.value = _data.value.copy(avatarId = code)
        // Además se intenta guardar en el servidor
        viewModelScope.launch {
            userRepository.getProfileWithEtag().getOrNull()?.etag?.let { etag ->
                userRepository.updateProfile(etag, null, avatarId = code)
            }
        }
    }
}

class ProfileViewModelFactory(
    private val userRepository: UserRepository,
    private val progressRepository: ProgressRepository,
    private val subjectRepository: SubjectRepository,
    private val taskRepository: TaskRepository,
    private val storeRepository: StoreRepository
) : ViewModelProvider.Factory {

    @Suppress("UNCHECKED_CAST")
    override fun <T : ViewModel> create(modelClass: Class<T>): T {
        if (modelClass.isAssignableFrom(ProfileViewModel::class.java)) {
            return ProfileViewModel(
                userRepository,
                progressRepository,
                subjectRepository,
                taskRepository,
                storeRepository
            ) as T
        }

        throw IllegalArgumentException("ViewModel desconocido: ${modelClass.name}")
    }
}
