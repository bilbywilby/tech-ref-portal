package security.skeleton.core.security

sealed interface SecurityGuardResult<out T> {
    data class Allowed<T>(val value: T) : SecurityGuardResult<T>
    data class Denied(val reason: String) : SecurityGuardResult<Nothing>
}

fun <T> evaluateIntegrityGuard(
    provider: KeystoreProvider,
    operationName: String,
    block: () -> T
): SecurityGuardResult<T> {
    if (!provider.verifyIntegrity()) {
        return SecurityGuardResult.Denied("Integrity check denied for $operationName")
    }
    return try {
        SecurityGuardResult.Allowed(block())
    } catch (ex: IllegalStateException) {
        SecurityGuardResult.Denied(ex.message ?: "Integrity state error during $operationName")
    }
}
