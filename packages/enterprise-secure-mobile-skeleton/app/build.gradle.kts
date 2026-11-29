plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "security.skeleton.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "security.skeleton.app"
        minSdk = 29
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation(project(":core:domain"))
    implementation(project(":core:data"))
    implementation(project(":core:security"))
    implementation(project(":core:ui"))
    implementation(project(":feature:journal"))

    testImplementation("junit:junit:4.13.2")
    testImplementation("com.tngtech.archunit:archunit-junit4:1.3.0")
}
