package security.skeleton.core.security

sealed interface SecurityGuardResult<out T> {
    data class Success<T>(val value: T) : SecurityGuardResult<T>
    data class Failure(val reason: String) : SecurityGuardResult<Nothing>
}

fun <T> evaluateIntegrityGuard(
    provider: KeystoreProvider,
    operationName: String,
    block: () -> T
): SecurityGuardResult<T> {
    if (!provider.verifyIntegrity()) {
        return SecurityGuardResult.Failure("Integrity check failed for $operationName")
    }
    return try {
        SecurityGuardResult.Success(block())
    } catch (ex: IllegalStateException) {
        SecurityGuardResult.Failure(ex.message ?: "Integrity state error during $operationName")
    }
}
