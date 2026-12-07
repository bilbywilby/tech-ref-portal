package security.skeleton.core.security

interface KeystoreProvider {
    fun verifyIntegrity(): SecurityGuardResult<Unit>
    fun hasAlias(alias: String): Boolean
}

class DefaultKeystoreProvider(
    private val integrityHealthy: Boolean = true,
    private val aliases: Set<String> = emptySet()
) : KeystoreProvider {
    override fun verifyIntegrity(): SecurityGuardResult<Unit> {
        return if (integrityHealthy) {
            SecurityGuardResult.Success(Unit)
        } else {
            SecurityGuardResult.Failure("Keystore hardware integrity check failed")
        }
    }

    override fun hasAlias(alias: String): Boolean = alias in aliases
}
