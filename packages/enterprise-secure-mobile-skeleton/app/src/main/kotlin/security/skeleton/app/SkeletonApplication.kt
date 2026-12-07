package security.skeleton.app

import android.app.Application
import security.skeleton.core.data.EncryptedJournalRepository
import security.skeleton.core.data.SqlCipherDatabaseConfig
import security.skeleton.core.security.AuditLogger
import security.skeleton.core.security.DefaultKeystoreProvider
import security.skeleton.core.security.SecurityGuardResult
import security.skeleton.core.security.SpkiCertificatePinnerConfig
import security.skeleton.feature.journal.JournalController

class SkeletonApplication : Application() {
    lateinit var journalController: JournalController
        private set

    override fun onCreate() {
        super.onCreate()
        val keystoreProvider = DefaultKeystoreProvider(
            integrityHealthy = true,
            aliases = setOf("sqlcipher_journal_key")
        )
        val auditLogger = AuditLogger()
        val pinner = SpkiCertificatePinnerConfig()
        val dbConfig = SqlCipherDatabaseConfig(
            databaseName = "journal.enc.db",
            keyAlias = "sqlcipher_journal_key",
            pageSizeBytes = 4096
        )
        val repository = EncryptedJournalRepository(keystoreProvider, dbConfig)
        journalController = JournalController(repository)
        when (val res = auditLogger.append("SkeletonApplication initialized (pins=${pinner.pinsFor("localhost").size})")) {
            is SecurityGuardResult.Success -> Unit
            is SecurityGuardResult.Failure -> throw IllegalStateException(res.reason)
        }
    }
}
