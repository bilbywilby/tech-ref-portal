#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

SEC_TEST_DIR="$PKG_DIR/core/security/src/test/kotlin/security/skeleton/core/security"
DATA_TEST_DIR="$PKG_DIR/core/data/src/test/kotlin/security/skeleton/core/data"

mkdir -p "$SEC_TEST_DIR" "$DATA_TEST_DIR"

cat << 'INNER' > "$PKG_DIR/core/security/build.gradle.kts"
plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "security.skeleton.core.security"
    compileSdk = 35

    defaultConfig {
        minSdk = 29
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
}
INNER

cat << 'INNER' > "$SEC_TEST_DIR/AndroidKeystoreManagerTest.kt"
package security.skeleton.core.security

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test

private class ControllableKeystoreProvider(
    private var valid: Boolean = true
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = valid
    fun setValid(value: Boolean) {
        valid = value
    }
}

class AndroidKeystoreManagerTest {

    @Test
    fun wrapsStoresLoadsAndZeroizesSecretBuffers() {
        val provider = ControllableKeystoreProvider(valid = true)
        val manager = AndroidKeystoreManager(provider)
        val alias = manager.ensureWrappingKey("journal_wrap_key")
        assertEquals("journal_wrap_key", alias)

        val secret = byteArrayOf(1, 2, 3, 4, 5, 6, 7, 8)
        val expectedCopy = secret.copyOf()

        manager.storeWrappedSecret("db_key", secret)
        assertArrayEquals(ByteArray(8), secret)

        val loaded = manager.loadWrappedSecret("db_key")
        assertNotNull(loaded)
        assertArrayEquals(expectedCopy, loaded)

        manager.zeroize(loaded!!)
        assertArrayEquals(ByteArray(8), loaded)
    }

    @Test(expected = IllegalStateException::class)
    fun failsClosedWhenIntegrityCheckFails() {
        val provider = ControllableKeystoreProvider(valid = false)
        val manager = AndroidKeystoreManager(provider)
        manager.generateEphemeralPassphrase(32)
    }
}
INNER

cat << 'INNER' > "$SEC_TEST_DIR/SpkiCertificatePinnerConfigTest.kt"
package security.skeleton.core.security

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class SpkiCertificatePinnerConfigTest {

    @Test
    fun validatesPinsAndResolvesMatchingHost() {
        val spec = SpkiPinSpec(
            hostPattern = "api.example.org",
            primarySha256Spki = "sha256/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
            backupSha256Spki = "sha256/BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=",
            requireTls13 = true
        )
        val config = SpkiCertificatePinnerConfig(listOf(spec))
        val validated = config.validate()

        assertEquals(1, validated.size)
        assertEquals(spec, config.pinForHost("API.EXAMPLE.ORG"))
        assertNull(config.pinForHost("unpinned.example.org"))
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsIdenticalPrimaryAndBackupPins() {
        val duplicatePin = "sha256/CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC="
        val config = SpkiCertificatePinnerConfig(
            listOf(
                SpkiPinSpec(
                    hostPattern = "api.example.org",
                    primarySha256Spki = duplicatePin,
                    backupSha256Spki = duplicatePin
                )
            )
        )
        config.validate()
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsPinMissingSha256Prefix() {
        val config = SpkiCertificatePinnerConfig(
            listOf(
                SpkiPinSpec(
                    hostPattern = "api.example.org",
                    primarySha256Spki = "invalid-pin",
                    backupSha256Spki = "sha256/DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD="
                )
            )
        )
        config.validate()
    }
}
INNER

cat << 'INNER' > "$DATA_TEST_DIR/SqlCipherSessionGuardTest.kt"
package security.skeleton.core.data

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test
import security.skeleton.core.security.KeystoreProvider

private class GuardTestKeystoreProvider(
    private val valid: Boolean = true
) : KeystoreProvider {
    override fun getOrCreateAesKeyAlias(alias: String): String = alias
    override fun verifyIntegrity(): Boolean = valid
}

class SqlCipherSessionGuardTest {

    @Test
    fun opensAndZeroizesEphemeralSessionKey() {
        val provider = GuardTestKeystoreProvider(valid = true)
        val config = SqlCipherDatabaseConfig(
            databaseName = "audit_journal.db",
            cipherPageSizeBytes = 4096,
            kdfIterations = 256000
        )
        val guard = SqlCipherSessionGuard(
            keystoreProvider = provider,
            config = config
        )

        assertEquals("audit_journal.db", guard.databaseName())
        val key = guard.openSessionKey("test_sqlcipher_alias")
        assertEquals(32, key.size)

        guard.closeSessionKey(key)
        assertArrayEquals(ByteArray(32), key)
    }

    @Test(expected = IllegalStateException::class)
    fun blocksSessionKeyWhenIntegrityInvalid() {
        val provider = GuardTestKeystoreProvider(valid = false)
        val guard = SqlCipherSessionGuard(keystoreProvider = provider)
        guard.openSessionKey()
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsWeakKdfIterationCount() {
        SqlCipherDatabaseConfig(kdfIterations = 1000)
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
