package security.skeleton.core.security

sealed interface SecurityGuardResult<out T> {
    data class Success<T>(val value: T) : SecurityGuardResult<T>
    data class Failure(val reason: String) : SecurityGuardResult<Nothing>
}
