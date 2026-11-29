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
