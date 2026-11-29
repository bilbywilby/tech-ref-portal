package security.skeleton.arch;

import com.tngtech.archunit.core.domain.JavaClasses;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.lang.ArchRule;
import org.junit.Test;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

public class ArchitectureTest {

    private static final JavaClasses IMPORTED_CLASSES = new ClassFileImporter()
            .withImportOption(ImportOption.Predefined.DO_NOT_INCLUDE_TESTS)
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
                        "kotlinx..",
                        "android..",
                        "androidx.."
                );
        rule.check(IMPORTED_CLASSES);
    }
}
