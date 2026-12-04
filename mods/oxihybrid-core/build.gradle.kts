// Primul mod al proiectului. Nu e un mod de conținut (nu adaugă blocuri, itemi,
// mobi) — e modul care ține serverul în picioare când partea nativă nu e
// disponibilă.
//
// De ce primul: regula proprietarului e „modurile noastre trebuie să meargă pe
// un Forge pur". Modul ăsta e cel care decide DACĂ se folosește partea nativă.
// Dacă el e cuplat de serverul nostru, toate celelalte moștenesc cuplajul.
// Așa că el se testează primul.
//
// NICIO dependență de OxiHybrid în afară de Forge. Zero referințe la CatServer,
// la patcher-ul nostru sau la native/. Se încarcă pe un Forge 1.16.5 gol.

plugins {
    java
}

group = "ro.oxihybrid"
version = "0.1.0"

java {
    toolchain {
        languageVersion.set(JavaLanguageVersion.of(8))
    }
    // Forge 1.16.5 rulează pe Java 8. Compilăm pe 8 chiar dacă mașina are 11
    // sau 17 — altfel jar-ul se încarcă pe serverul de dezvoltare și crapă la
    // jucătorul cu JDK 8. Aici nu e stil, e compatibilitate.
}

repositories {
    mavenCentral()
    maven("https://maven.minecraftforge.net/")
}

val mcVersion = "1.16.5"
val forgeVersion = "36.2.34"

dependencies {
    minecraft("net.minecraftforge:forge:${mcVersion}-${forgeVersion}")
    testImplementation("org.junit.jupiter:junit-jupiter:5.10.2")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

tasks.withType<JavaCompile> {
    options.encoding = "UTF-8"
}

// Manifestul jar-ului. `FMLModType` lipsă = mod normal, încărcat de Forge.
// Nu declarăm nicio dependență în afara de forge: asta e chiar testul.
tasks.jar {
    manifest {
        attributes(
            "Implementation-Title" to "OxiHybrid Core",
            "Implementation-Version" to project.version,
            "Specification-Vendor" to "OxiHybrid",
        )
    }
}

tasks.test {
    useJUnitPlatform()
    testLogging {
        events("passed", "failed", "skipped")
        showStandardStreams = true
    }
}
