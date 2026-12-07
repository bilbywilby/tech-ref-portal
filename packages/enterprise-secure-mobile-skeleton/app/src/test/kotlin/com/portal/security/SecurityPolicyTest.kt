package com.portal.security

class SecurityPolicyTest {
    fun policyDefaultsEnforceZeroTrust(): Boolean {
        val policy = PinningPolicy(
            host = "api.portal.local",
            primarySpkiSha256 = "0000000000000000000000000000000000000000000000000000000000000000",
            backupSpkiSha256 = "1111111111111111111111111111111111111111111111111111111111111111"
        )
        return policy.enforceZeroTrustStorage
    }
}
