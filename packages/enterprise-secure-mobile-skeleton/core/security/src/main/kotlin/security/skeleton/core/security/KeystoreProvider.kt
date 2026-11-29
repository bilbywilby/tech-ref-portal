package security.skeleton.core.security

interface KeystoreProvider {
    fun getOrCreateAesKeyAlias(alias: String): String
    fun verifyIntegrity(): Boolean
}

class DefaultKeystoreProvider : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = true
}
