#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"
ARCH_DIR="$PKG_DIR/app/src/test/java/security/skeleton/arch"

mkdir -p \
  "$ARCH_DIR" \
  "$PKG_DIR/core/domain" \
  "$PKG_DIR/core/data" \
  "$PKG_DIR/core/security" \
  "$PKG_DIR/core/ui" \
  "$PKG_DIR/feature/journal"

cat << 'INNER' > "$PKG_DIR/settings.gradle.kts"
rootProject.name = "enterprise-secure-mobile-skeleton"

include(
    ":app",
    ":core:domain",
    ":core:data",
    ":core:security",
    ":core:ui",
    ":feature:journal"
)
INNER

cat << 'INNER' > "$PKG_DIR/build.gradle.kts"
plugins {
    id("com.android.application") version "8.7.3" apply false
    id("com.android.library") version "8.7.3" apply false
    id("org.jetbrains.kotlin.android") version "2.0.21" apply false
}
INNER

cat << 'INNER' > "$PKG_DIR/app/build.gradle.kts"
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
INNER

for mod in "core/domain" "core/data" "core/security" "core/ui" "feature/journal"; do
  ns_suffix="$(printf '%s' "$mod" | tr '/' '.')"
  cat << INNER > "$PKG_DIR/$mod/build.gradle.kts"
plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "security.skeleton.$ns_suffix"
    compileSdk = 35

    defaultConfig {
        minSdk = 29
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
INNER
done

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
