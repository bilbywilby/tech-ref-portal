pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

rootProject.name = "enterprise-secure-mobile-skeleton"

include(
    ":app",
    ":core:domain",
    ":core:data",
    ":core:security",
    ":core:ui",
    ":feature:journal"
)

dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
    }
}
