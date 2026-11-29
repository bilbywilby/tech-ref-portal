package security.skeleton.app

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import security.skeleton.core.data.SqlCipherDatabaseConfig
import security.skeleton.core.security.AndroidKeystoreManager
import security.skeleton.core.security.AuditLogger
import security.skeleton.core.security.KeystoreProvider
import security.skeleton.core.security.SecurityGuardResult
import security.skeleton.core.security.SpkiCertificatePinnerConfig

class SkeletonApplication(
    private val keystoreProvider: KeystoreProvider,
    private val dbConfig: SqlCipherDatabaseConfig = SqlCipherDatabaseConfig(),
    private val initialPins: Map<String, Set<String>> = emptyMap(),
    private val keyAlias: String = "enterprise_journal_master_key"
) {
    private val lock = ReentrantLock()
    private var initialized: Boolean = false

    val keystoreManager: AndroidKeystoreManager = AndroidKeystoreManager(keystoreProvider)
    val auditLogger: AuditLogger = AuditLogger()
    val certificatePinner: SpkiCertificatePinnerConfig = SpkiCertificatePinnerConfig(initialPins)

    fun bootstrap(): SecurityGuardResult<String> = lock.withLock {
        if (initialized) {
            return@withLock SecurityGuardResult.Success(keyAlias.trim())
        }
        val aliasResult = keystoreManager.ensureKeyAlias(keyAlias)
        if (aliasResult is SecurityGuardResult.Failure) {
            return@withLock SecurityGuardResult.Failure(aliasResult.reason)
        }
        val activeAlias = (aliasResult as SecurityGuardResult.Success).value
        try {
            dbConfig.validateSession(activeAlias)
        } catch (ex: IllegalStateException) {
            return@withLock SecurityGuardResult.Failure(ex.message ?: "SQLCipher session guard failed")
        }
        auditLogger.append("APP_BOOTSTRAP", "SkeletonApplication", "activeAlias=$activeAlias", System.currentTimeMillis())
        initialized = true
        SecurityGuardResult.Success(activeAlias)
    }

    fun isInitialized(): Boolean = lock.withLock {
        initialized
    }
}
