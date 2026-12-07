package security.skeleton.core.security

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

class AuditLogger {
    private val lock = ReentrantLock()
    private val entries = mutableListOf<String>()

    fun append(event: String): SecurityGuardResult<Int> = lock.withLock {
        if (event.isBlank()) {
            return@withLock SecurityGuardResult.Failure("Audit event must not be blank")
        }
        entries.add(event)
        SecurityGuardResult.Success(entries.size)
    }

    fun snapshot(): List<String> = lock.withLock {
        entries.toList()
    }
}
