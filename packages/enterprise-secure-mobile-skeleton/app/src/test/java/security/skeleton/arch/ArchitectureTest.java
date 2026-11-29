package security.skeleton.arch;

import com.tngtech.archunit.base.DescribedPredicate;
import com.tngtech.archunit.core.domain.JavaClass;
import com.tngtech.archunit.core.domain.JavaClasses;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.lang.ArchRule;
import org.junit.Test;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

public class ArchitectureTest {

    private static final DescribedPredicate<JavaClass> NON_GENERATED_CLASSES =
            new DescribedPredicate<JavaClass>("non-generated Android classes") {
                @Override
                public boolean test(JavaClass input) {
                    String name = input.getSimpleName();
                    return !"R".equals(name)
                            && !name.startsWith("R$")
                            && !"BuildConfig".equals(name);
                }
            };

    private static final JavaClasses IMPORTED_CLASSES = new ClassFileImporter()
            .withImportOption(ImportOption.Predefined.DO_NOT_INCLUDE_TESTS)
            .importPackages("security.skeleton")
            .that(NON_GENERATED_CLASSES);

    private static void checkRule(ArchRule rule) {
        try {
            rule.check(IMPORTED_CLASSES);
        } catch (AssertionError err) {
            System.err.println("=== ARCHUNIT VIOLATION ===");
            System.err.println(err.getMessage());
            System.err.println("=== END ARCHUNIT VIOLATION ===");
            throw err;
        }
    }

    @Test
    public void domainMustNotDependOnAndroidOrDataOrSecurity() {
        ArchRule rule = noClasses()
                .that().resideInAPackage("security.skeleton.core.domain..")
                .should().dependOnClassesThat().resideInAnyPackage(
                        "android..",
                        "androidx..",
                        "security.skeleton.core.data..",
                        "security.skeleton.core.security..",
                        "security.skeleton.core.ui..",
                        "security.skeleton.feature.."
                );
        checkRule(rule);
    }

    @Test
    public void securityMustNotDependOnDataOrUiOrFeature() {
        ArchRule rule = noClasses()
                .that().resideInAPackage("security.skeleton.core.security..")
                .should().dependOnClassesThat().resideInAnyPackage(
                        "security.skeleton.core.data..",
                        "security.skeleton.core.ui..",
                        "security.skeleton.feature.."
                );
        checkRule(rule);
    }

    @Test
    public void uiMustNotDependOnDataOrSecurityInternals() {
        ArchRule rule = noClasses()
                .that().resideInAPackage("security.skeleton.core.ui..")
                .should().dependOnClassesThat().resideInAnyPackage(
                        "security.skeleton.core.data..",
                        "security.skeleton.core.security.."
                );
        checkRule(rule);
    }

    @Test
    public void featureModulesMustNotDependOnOtherFeatures() {
        ArchRule rule = noClasses()
                .that().resideInAPackage("security.skeleton.feature.journal..")
                .should().dependOnClassesThat().resideInAnyPackage(
                        "security.skeleton.feature.."
                ).because("feature modules must remain isolated from other feature packages");
        checkRule(rule);
    }
}
