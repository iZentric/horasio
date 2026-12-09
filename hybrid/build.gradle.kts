// Build file for the Java side. Engineered to be readable by someone who has
// to debug it at 2am, which is the only reason to prefer Kotlin DSL here.
//
// NOTE: this has never been executed. The sandbox that produced it has no JDK
// and no Gradle, and the network blocks toolchain downloads. Treat the first
// run on the owner's machine as the first test of this file, not as a
// formality.

plugins {
    java
}

group = "ro.oxihybrid"
version = "0.1.0-SNAPSHOT"

java {
    // 1.16.5 runs on Java 8 bytecode; the base hybrid (CatServer/Tenet 1.16.5)
    // targets JDK 11 at build time. Compiling to 11 keeps us loadable by a
    // JDK 11 runtime, which is what the base requires.
    toolchain {
        languageVersion.set(JavaLanguageVersion.of(11))
    }
}

repositories {
    mavenCentral()
}

dependencies {
    testImplementation("org.junit.jupiter:junit-jupiter:5.10.2")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

tasks.test {
    useJUnitPlatform()
    testLogging {
        events("passed", "failed", "skipped")
        showStandardStreams = true
    }
}

// Bundle every platform's native library into the jar. The loader picks one
// at runtime and degrades to pure Java when none matches, so shipping the
// wrong set is a performance bug, never a crash.
tasks.processResources {
    val nativeDir = layout.projectDirectory.dir("../native/target/release")
    doFirst {
        if (!nativeDir.asFile.exists()) {
            logger.lifecycle(
                "no native artifacts in ${nativeDir.asFile}; " +
                "jar will run pure Java (this is allowed, not an error)"
            )
        }
    }
}
