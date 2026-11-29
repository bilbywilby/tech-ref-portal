package security.skeleton.core.security

import java.nio.charset.StandardCharsets
import java.security.MessageDigest
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

data class AuditRecord(
    val sequence: Long,
    val timestampEpochMs: Long,
    val eventType: String,
    val actor: String,
    val detail: String,
    val previousHashHex: String,
    val recordHashHex: String
)

class AuditLogger(
    private val provider: KeystoreProvider = DefaultKeystoreProvider()
) {
    private val lock = ReentrantLock()
    private val records = mutableListOf<AuditRecord>()

    fun append(
        eventType: String,
        actor: String,
        detail: String,
        timestampEpochMs: Long
    ): AuditRecord = lock.withLock {
        check(provider.verifyIntegrity()) { "AuditLogger blocked: keystore integrity check failed" }
        require(eventType.isNotBlank()) { "eventType must not be blank" }
        require(actor.isNotBlank()) { "actor must not be blank" }
        require(detail.isNotBlank()) { "detail must not be blank" }

        val nextSeq = (records.lastOrNull()?.sequence ?: 0L) + 1L
        val prevHash = records.lastOrNull()?.recordHashHex ?: GENESIS_HASH
        val payload = "$nextSeq|$timestampEpochMs|$eventType|$actor|$detail|$prevHash"
        val digest = sha256Hex(payload)

        val record = AuditRecord(
            sequence = nextSeq,
            timestampEpochMs = timestampEpochMs,
            eventType = eventType,
            actor = actor,
            detail = detail,
            previousHashHex = prevHash,
            recordHashHex = digest
        )
        records.add(record)
        record
    }

    fun snapshot(): List<AuditRecord> = lock.withLock {
        records.toList()
    }

    fun verifyChain(): Boolean = lock.withLock {
        var expectedPrev = GENESIS_HASH
        var expectedSeq = 1L
        for (rec in records) {
            if (rec.sequence != expectedSeq) return@withLock false
            if (rec.previousHashHex != expectedPrev) return@withLock false
            val recomputed = sha256Hex(
                "${rec.sequence}|${rec.timestampEpochMs}|${rec.eventType}|${rec.actor}|${rec.detail}|${rec.previousHashHex}"
            )
            if (rec.recordHashHex != recomputed) return@withLock false
            expectedPrev = rec.recordHashHex
            expectedSeq += 1L
        }
        true
    }

    private fun sha256Hex(input: String): String {
        val md = MessageDigest.getInstance("SHA-256")
        val bytes = md.digest(input.toByteArray(StandardCharsets.UTF_8))
        val out = StringBuilder(bytes.size * 2)
        for (b in bytes) {
            val v = b.toInt() and 0xff
            if (v < 16) out.append('0')
            out.append(Integer.toHexString(v))
        }
        return out.toString()
    }

    companion object {
        const val GENESIS_HASH =
            "0000000000000000000000000000000000000000000000000000000000000000"
    }
}
