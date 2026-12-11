pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
        // Huawei Push Kit
        maven { url = uri("https://developer.huawei.com/repo/") }
    }
}

rootProject.name = "wasla-android"
include(":wasla", ":sample")
