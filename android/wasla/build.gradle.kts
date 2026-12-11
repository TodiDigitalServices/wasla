plugins {
    id("com.android.library")
    id("maven-publish")
}

// JitPack sets GROUP and VERSION; local builds use the defaults.
group = System.getenv("GROUP") ?: "com.todi"
version = System.getenv("VERSION") ?: "0.1.1"

// Keep the published metadata and stdlib readable by apps on Kotlin 2.1 and newer.
kotlin {
    coreLibrariesVersion = "2.1.21"
    compilerOptions {
        languageVersion.set(org.jetbrains.kotlin.gradle.dsl.KotlinVersion.KOTLIN_2_1)
        apiVersion.set(org.jetbrains.kotlin.gradle.dsl.KotlinVersion.KOTLIN_2_1)
    }
}

android {
    namespace = "com.todi.wasla.core"
    compileSdk = 36

    defaultConfig {
        minSdk = 24
        consumerProguardFiles("consumer-rules.pro")
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    publishing {
        singleVariant("release") {
            withSourcesJar()
        }
    }

    testOptions {
        unitTests.isReturnDefaultValues = true
    }
}

dependencies {
    api("com.google.firebase:firebase-messaging:26.0.3")
    implementation("com.google.android.gms:play-services-base:18.11.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.10.2")

    // Optional: the app opts in to Huawei by adding com.huawei.hms:push itself.
    compileOnly("com.huawei.hms:push:6.13.0.302")

    testImplementation("junit:junit:4.13.2")
}

afterEvaluate {
    publishing {
        publications {
            create<MavenPublication>("release") {
                from(components["release"])
                groupId = project.group.toString()
                artifactId = "wasla"
                version = project.version.toString()
                pom {
                    name.set("Wasla")
                    description.set("One API for push notifications on Android: FCM on Google devices, Push Kit on Huawei.")
                    url.set("https://github.com/TodiDigitalServices/wasla")
                    licenses {
                        license {
                            name.set("Apache-2.0")
                            url.set("https://www.apache.org/licenses/LICENSE-2.0")
                        }
                    }
                }
            }
        }
        repositories {
            // Used by the GitHub Packages workflow; needs GITHUB_ACTOR and GITHUB_TOKEN.
            maven {
                name = "GitHubPackages"
                url = uri("https://maven.pkg.github.com/TodiDigitalServices/wasla")
                credentials {
                    username = System.getenv("GITHUB_ACTOR")
                    password = System.getenv("GITHUB_TOKEN")
                }
            }
        }
    }
}
