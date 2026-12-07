package security.skeleton.arch;

import com.tngtech.archunit.core.domain.JavaClasses;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.lang.ArchRule;
import org.junit.Test;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

public class ArchitectureTest {

    private static JavaClasses importedClasses() {
        return new ClassFileImporter()
                .withImportOption(ImportOption.Predefined.DO_NOT_INCLUDE_TESTS)
                .importPackages("security.skeleton")
                .that(com.tngtech.archunit.core.domain.JavaClass.Predicates.resideOutsideOfPackage("..R.."))
                .that(com.tngtech.archunit.core.domain.JavaClass.Predicates.simpleNameNotEndingWith("BuildConfig"))
                .that(com.tngtech.archunit.core.domain.JavaClass.Predicates.simpleNameNotStartingWith("R$"))
                .that(com.tngtech.archunit.core.domain.JavaClass.Predicates.simpleNameNotEqualTo("R"));
    }

    @Test
    public void domain_should_not_depend_on_outer_layers() {
        ArchRule rule = noClasses()
                .that().resideInAPackage("security.skeleton.core.domain..")
                .should().dependOnClassesThat().resideInAnyPackage(
                        "security.skeleton.core.data..",
                        "security.skeleton.core.security..",
                        "security.skeleton.core.ui..",
                        "security.skeleton.feature.journal..",
                        "security.skeleton.app..",
                        "android.."
                );
        rule.check(importedClasses());
    }

    @Test
    public void ui_should_not_depend_on_data_or_security() {
        ArchRule rule = noClasses()
                .that().resideInAPackage("security.skeleton.core.ui..")
                .should().dependOnClassesThat().resideInAnyPackage(
                        "security.skeleton.core.data..",
                        "security.skeleton.core.security..",
                        "security.skeleton.feature.journal..",
                        "security.skeleton.app.."
                );
        rule.check(importedClasses());
    }
}
