plugins {
    id("com.android.application") version "9.4.1" apply false
    id("org.jetbrains.kotlin.plugin.compose") version "2.4.21" apply false
    id("com.google.devtools.ksp") version "2.3.15" apply false
    id("com.google.dagger.hilt.android") version "2.61" apply false
}
val ktlint = configurations.create("ktlint") { attributes.attribute(Bundling.BUNDLING_ATTRIBUTE, objects.named(Bundling.SHADOWED)) }
dependencies { ktlint("com.pinterest.ktlint:ktlint-cli:1.8.0") }
for (mode in listOf("Check", "Format")) {
    tasks.register<JavaExec>("ktlint$mode") {
        classpath = ktlint
        mainClass.set("com.pinterest.ktlint.Main")
        if (mode == "Format") args("-F")
        args("app/src/**/*.kt")
    }
}

