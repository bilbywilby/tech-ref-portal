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
DATA_KT_DIR="$PKG_DIR/core/data/src/main/kotlin/security/skeleton/core/data"

mkdir -p "$SEC_KT_DIR" "$DATA_KT_DIR"

cat << 'INNER' > "$SEC_KT_DIR/AndroidKeystoreManager.kt"
package security.skeleton.core.security

import java.security.SecureRandom
import java.util.concurrent.ConcurrentHashMap

class AndroidKeystoreManager(
    private val provider: KeystoreProvider = DefaultKeystoreProvider()
) {
    private val wrappedKeyStore = ConcurrentHashMap<String, ByteArray>()

    fun ensureWrappingKey(alias: String): String {
        check(provider.verifyIntegrity()) { "Keystore integrity verification failed" }
        return provider.getOrCreateAesKeyAlias(alias)
    }

    fun generateEphemeralPassphrase(lengthBytes: Int = 32): ByteArray {
        check(provider.verifyIntegrity()) { "Keystore integrity verification failed" }
        require(lengthBytes >= 16) { "Passphrase entropy must be at least 16 bytes" }
        val bytes = ByteArray(lengthBytes)
        SecureRandom().nextBytes(bytes)
        return bytes
    }

    fun storeWrappedSecret(alias: String, secret: ByteArray) {
        check(provider.verifyIntegrity()) { "Keystore integrity verification failed" }
        wrappedKeyStore[alias] = secret.copyOf()
        secret.fill(0)
    }

    fun loadWrappedSecret(alias: String): ByteArray? {
        check(provider.verifyIntegrity()) { "Keystore integrity verification failed" }
        return wrappedKeyStore[alias]?.copyOf()
    }

    fun zeroize(buffer: ByteArray) {
        buffer.fill(0)
    }
}
INNER

cat << 'INNER' > "$SEC_KT_DIR/SpkiCertificatePinnerConfig.kt"
package security.skeleton.core.security

data class SpkiPinSpec(
    val hostPattern: String,
    val primarySha256Spki: String,
    val backupSha256Spki: String,
    val requireTls13: Boolean = true
)

class SpkiCertificatePinnerConfig(
    private val specs: List<SpkiPinSpec>
) {
    fun validate(): List<SpkiPinSpec> {
        specs.forEach { spec ->
            require(spec.hostPattern.isNotBlank()) { "Host pattern must not be blank" }
            require(spec.primarySha256Spki.startsWith("sha256/")) {
                "Primary SPKI pin must use sha256/ prefix for ${spec.hostPattern}"
            }
            require(spec.backupSha256Spki.startsWith("sha256/")) {
                "Backup SPKI pin must use sha256/ prefix for ${spec.hostPattern}"
            }
            require(spec.primarySha256Spki != spec.backupSha256Spki) {
                "Backup SPKI pin must differ from primary pin for ${spec.hostPattern}"
            }
        }
        return specs.toList()
    }

    fun pinForHost(host: String): SpkiPinSpec? =
        validate().firstOrNull { it.hostPattern.equals(host, ignoreCase = true) }
}
INNER

cat << 'INNER' > "$DATA_KT_DIR/SqlCipherDatabaseConfig.kt"
package security.skeleton.core.data

import security.skeleton.core.security.AndroidKeystoreManager
import security.skeleton.core.security.KeystoreProvider

data class SqlCipherDatabaseConfig(
    val databaseName: String = "enterprise_journal.db",
    val cipherPageSizeBytes: Int = 4096,
    val kdfIterations: Int = 256000
) {
    init {
        require(databaseName.isNotBlank()) { "Database name must not be blank" }
        require(cipherPageSizeBytes in listOf(512, 1024, 2048, 4096, 8192, 16384, 32768, 65536)) {
            "Unsupported SQLCipher page size: $cipherPageSizeBytes"
        }
        require(kdfIterations >= 64000) { "KDF iterations too low for enterprise security" }
    }
}

class SqlCipherSessionGuard(
    private val keystoreProvider: KeystoreProvider,
    private val keystoreManager: AndroidKeystoreManager = AndroidKeystoreManager(keystoreProvider),
    private val config: SqlCipherDatabaseConfig = SqlCipherDatabaseConfig()
) {
    fun openSessionKey(keyAlias: String = "journal_sqlcipher_key"): ByteArray {
        check(keystoreProvider.verifyIntegrity()) { "Security integrity check failed before opening database" }
        keystoreManager.ensureWrappingKey(keyAlias)
        return keystoreManager.generateEphemeralPassphrase(32)
    }

    fun closeSessionKey(keyMaterial: ByteArray) {
        keystoreManager.zeroize(keyMaterial)
    }

    fun databaseName(): String = config.databaseName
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
