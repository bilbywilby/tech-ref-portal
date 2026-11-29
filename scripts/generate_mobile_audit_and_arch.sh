#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

SEC_KT_DIR="$PKG_DIR/core/security/src/main/kotlin/security/skeleton/core/security"
SEC_TEST_DIR="$PKG_DIR/core/security/src/test/kotlin/security/skeleton/core/security"
ARCH_DIR="$PKG_DIR/app/src/test/java/security/skeleton/arch"

mkdir -p "$SEC_KT_DIR" "$SEC_TEST_DIR" "$ARCH_DIR"

cat << 'INNER' > "$SEC_KT_DIR/AuditLogger.kt"
package security.skeleton.core.security

import java.nio.charset.StandardCharsets
import java.security.MessageDigest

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
    private val records = mutableListOf<AuditRecord>()

    fun append(
        eventType: String,
        actor: String,
        detail: String,
        timestampEpochMs: Long
    ): AuditRecord {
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
        return record
    }

    fun snapshot(): List<AuditRecord> = records.toList()

    fun verifyChain(): Boolean {
        var expectedPrev = GENESIS_HASH
        var expectedSeq = 1L
        for (rec in records) {
            if (rec.sequence != expectedSeq) return false
            if (rec.previousHashHex != expectedPrev) return false
            val recomputed = sha256Hex(
                "${rec.sequence}|${rec.timestampEpochMs}|${rec.eventType}|${rec.actor}|${rec.detail}|${rec.previousHashHex}"
            )
            if (rec.recordHashHex != recomputed) return false
            expectedPrev = rec.recordHashHex
            expectedSeq += 1L
        }
        return true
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
INNER

cat << 'INNER' > "$SEC_TEST_DIR/AuditLoggerTest.kt"
package security.skeleton.core.security

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

private class AuditTestKeystoreProvider(
    private val valid: Boolean = true
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = valid
}

class AuditLoggerTest {

    @Test
    fun appendsMonotonicHashChainedRecordsAndVerifiesChain() {
        val logger = AuditLogger(AuditTestKeystoreProvider(valid = true))

        val r1 = logger.append("KEY_INIT", "security", "alias=journal_wrap_key", 1000L)
        val r2 = logger.append("DB_OPEN", "data", "db=enterprise_journal.db", 2000L)

        assertEquals(1L, r1.sequence)
        assertEquals(AuditLogger.GENESIS_HASH, r1.previousHashHex)
        assertEquals(2L, r2.sequence)
        assertEquals(r1.recordHashHex, r2.previousHashHex)
        assertEquals(2, logger.snapshot().size)
        assertTrue(logger.verifyChain())
    }

    @Test
    fun detectsTamperedAuditRecordHash() {
        val logger = AuditLogger(AuditTestKeystoreProvider(valid = true))
        val original = logger.append("ENTRY_SAVE", "journal", "id=j-1", 1000L)
        val mutated = original.copy(detail = "id=j-999")

        val snap = logger.snapshot().toMutableList()
        snap[0] = mutated

        val field = AuditLogger::class.java.getDeclaredField("records")
        field.isAccessible = true
        @Suppress("UNCHECKED_CAST")
        val backingList = field.get(logger) as MutableList<AuditRecord>
        backingList[0] = mutated

        assertFalse(logger.verifyChain())
    }

    @Test(expected = IllegalStateException::class)
    fun failsClosedWhenIntegrityCheckFails() {
        val logger = AuditLogger(AuditTestKeystoreProvider(valid = false))
        logger.append("ENTRY_DELETE", "journal", "id=j-1", 3000L)
    }
}
INNER

cat << 'INNER' > "$ARCH_DIR/ArchitectureTest.java"
package security.skeleton.arch;

import com.tngtech.archunit.core.domain.JavaClasses;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.lang.ArchRule;
import org.junit.Test;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

public class ArchitectureTest {

    private static final JavaClasses IMPORTED_CLASSES = new ClassFileImporter()
            .importPackages("security.skeleton");

    @Test
    public void domainMustNotDependOnAndroidOrDataOrSecurity() {
        ArchRule rule = noClasses()
                .that().resideInAPackage("..domain..")
                .should().dependOnClassesThat().resideInAnyPackage(
                        "android..",
                        "androidx..",
                        "..data..",
                        "..security..",
                        "..ui..",
                        "..feature.."
                );
        rule.check(IMPORTED_CLASSES);
    }

    @Test
    public void securityMustNotDependOnDataOrUiOrFeature() {
        ArchRule rule = noClasses()
                .that().resideInAPackage("..security..")
                .should().dependOnClassesThat().resideInAnyPackage(
                        "..data..",
                        "..ui..",
                        "..feature.."
                );
        rule.check(IMPORTED_CLASSES);
    }

    @Test
    public void uiMustNotDependOnDataOrSecurityInternals() {
        ArchRule rule = noClasses()
                .that().resideInAPackage("..ui..")
                .should().dependOnClassesThat().resideInAnyPackage(
                        "..data..",
                        "..security.."
                );
        rule.check(IMPORTED_CLASSES);
    }

    @Test
    public void featureModulesMustNotDependOnOtherFeatures() {
        ArchRule rule = classes()
                .that().resideInAPackage("..feature.journal..")
                .should().onlyDependOnClassesThat().resideInAnyPackage(
                        "security.skeleton.feature.journal..",
                        "security.skeleton.core.domain..",
                        "security.skeleton.core.ui..",
                        "security.skeleton.core.security..",
                        "java..",
                        "kotlin..",
                        "androidx.."
                );
        rule.check(IMPORTED_CLASSES);
    }
}
INNER

tmp_manifest="$(mktemp "$PKG_DIR/.MANIFEST.sha256.XXXXXX")"
(
  cd "$PKG_DIR"
  find . -type f ! -name 'MANIFEST.sha256' ! -name '.MANIFEST.sha256.*' | LC_ALL=C sort | xargs sha256sum > "$tmp_manifest"
)
chmod 0600 "$tmp_manifest"
mv -f "$tmp_manifest" "$PKG_DIR/MANIFEST.sha256"
printf 'Updated %s\n' "$PKG_DIR/MANIFEST.sha256"
