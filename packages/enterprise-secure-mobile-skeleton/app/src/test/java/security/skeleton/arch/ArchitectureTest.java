package security.skeleton.arch;

import com.tngtech.archunit.core.domain.JavaClasses;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.lang.ArchRule;
import java.util.regex.Pattern;
import org.junit.Test;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

public class ArchitectureTest {

    private static final Pattern GENERATED_ANDROID_CLASS =
            Pattern.compile(".*/(R|R\\$.*|BuildConfig)\\.class$");

    private static final ImportOption IGNORE_GENERATED_ANDROID =
            location -> !location.matches(GENERATED_ANDROID_CLASS);

    private static final JavaClasses IMPORTED_CLASSES = new ClassFileImporter()
            .withImportOption(ImportOption.Predefined.DO_NOT_INCLUDE_TESTS)
            .withImportOption(IGNORE_GENERATED_ANDROID)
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
        ArchRule rule = noClasses()
                .that().resideInAPackage("..feature.journal..")
                .should().dependOnClassesThat().resideInAnyPackage(
                        "..feature.."
                ).because("feature modules must remain isolated from other feature packages");
        rule.check(IMPORTED_CLASSES);
    }
}
