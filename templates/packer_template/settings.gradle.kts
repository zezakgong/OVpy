pluginManagement {
    repositories {
        google {
            content {
                includeGroupByRegex("com\\.android.*")
                includeGroupByRegex("com\\.google.*")
                includeGroupByRegex("androidx.*")
            }
        }
        mavenCentral()
        gradlePluginPortal()
        maven { url = uri("https://jcenter.bintray.com") }
        maven { url = uri("https://artifacts.applovin.com/android") } //applovin所需
        maven {url = uri("https://dl-maven-android.mintegral.com/repository/mbridge_android_sdk_oversea")} // mintegral广告所需
        maven { url = uri("https://android-sdk.is.com") } // ironsource
        // Chartboost
        maven { url = uri("https://cboost.jfrog.io/artifactory/chartboost-ads") }
        maven { url = uri("https://cboost.jfrog.io/artifactory/chartboost-mediation") }
        maven { url = uri("https://cboost.jfrog.io/artifactory/chartboost-core") }
        maven { url = uri("https://s3.amazonaws.com/smaato-sdk-releases/") }
        maven { url = uri("https://verve.jfrog.io/artifactory/verve-gradle-release") }
        maven {url = uri("https://jfrog.anythinktech.com/artifactory/overseas_sdk")}//Anythink(Core)
        maven {url = uri("https://artifact.bytedance.com/repository/pangle")}//Pangle
        // fat-aar 1.4.x 发布在 JitPack（aasitnikov fork），无 Gradle Plugin Marker
        maven { url = uri("https://www.jitpack.io") }
        maven {url = uri("https://cboost.jfrog.io/artifactory/chartboost-mediation")}
        //Bidmachine
        maven { url = uri("https://artifactory.bidmachine.io/bidmachine") }
        //SE SDK仓库地址
        maven { url = uri("https://maven-android.solar-engine.com/repository/se_sdk_for_android/") }
        maven { url = uri("https://developer.huawei.com/repo/") }
        maven { url = uri("https://developer.hihonor.com/repo/") }
        maven { url = uri("https://oss.sonatype.org/content/repositories/snapshots/") }
    }

    // com.kezong.fat-aar 没有发布 plugin marker，需映射到 JitPack 坐标
    resolutionStrategy {
        eachPlugin {
            if (requested.id.id == "com.kezong.fat-aar") {
                useModule("com.github.aasitnikov:fat-aar-android:${requested.version ?: "1.4.4"}")
            }
        }
    }

    plugins {
        id("com.kezong.fat-aar") version "1.4.4"
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        maven { url = uri("https://jcenter.bintray.com") }
        maven { url = uri("https://artifacts.applovin.com/android") } //applovin所需
        maven {url = uri("https://dl-maven-android.mintegral.com/repository/mbridge_android_sdk_oversea")} // mintegral广告所需
        maven { url = uri("https://android-sdk.is.com") } // ironsource
        // Chartboost
        maven { url = uri("https://cboost.jfrog.io/artifactory/chartboost-ads") }
        maven { url = uri("https://cboost.jfrog.io/artifactory/chartboost-mediation") }
        maven { url = uri("https://cboost.jfrog.io/artifactory/chartboost-core") }
        maven { url = uri("https://s3.amazonaws.com/smaato-sdk-releases/") }
        maven { url = uri("https://verve.jfrog.io/artifactory/verve-gradle-release") }
        maven {url = uri("https://jfrog.anythinktech.com/artifactory/overseas_sdk")}//Anythink(Core)
        maven {url = uri("https://artifact.bytedance.com/repository/pangle")}//Pangle
        maven { url = uri("https://www.jitpack.io") }
        maven {url = uri("https://cboost.jfrog.io/artifactory/chartboost-mediation")}
        //Bidmachine
        maven { url = uri("https://artifactory.bidmachine.io/bidmachine") }
        //SE SDK仓库地址
        maven { url = uri("https://maven-android.solar-engine.com/repository/se_sdk_for_android/") }
        maven { url = uri("https://developer.huawei.com/repo/") }
        maven { url = uri("https://developer.hihonor.com/repo/") }
        maven { url = uri("https://oss.sonatype.org/content/repositories/snapshots/") }
        // AppicAd (com.ydhwon) 私有 maven 仓库
        maven {
            url = uri("http://36.112.101.106:8081/repository/maven-public/")
            isAllowInsecureProtocol = true
            content { includeGroupByRegex("com\\.ydhwon.*") }
        }
    }
}

rootProject.name = "应用名称"
include(
    ":app"
)
