package com.portal.security

data class PinningPolicy(
    val host: String,
    val primarySpkiSha256: String,
    val backupSpkiSha256: String,
    val enforceZeroTrustStorage: Boolean = true
)
