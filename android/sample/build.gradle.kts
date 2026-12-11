plugins {
    id("com.android.application")
}

android {
    namespace = "com.todi.wasla.sample"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.todi.wasla.sample"
        minSdk = 24
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            signingConfig = signingConfigs.getByName("debug")
        }
    }
}

dependencies {
    implementation(project(":wasla"))
    // Opt in to Huawei Push Kit. Remove this line to ship a Google-only build.
    implementation("com.huawei.hms:push:6.13.0.302")
}

// FCM: drop your own google-services.json next to this file (it is gitignored).
if (file("google-services.json").exists()) {
    apply(plugin = "com.google.gms.google-services")
}
