# MyDiary (Android)

Android client for MyDiary. It reads and writes the same SQLite database
(`mydiary.db`) as the desktop app, so a diary can be moved between the two with
the Google Drive sync.

## Features

- Local SQLite storage, one database file
- Password protection with AES-256-GCM for titles and bodies
- Biometric unlock, with a password fallback
- Searchable, sortable entry list with a live word count
- Statistics: words by year, month or day, with averages
- Google Drive sync, upload or download on request

## Requirements

- JDK 17
- Android SDK with platform 36
- Gradle wrapper included (`gradlew` / `gradlew.bat`)

## Build and run

Open this directory in Android Studio and run the `app` configuration, or build
from the command line:

```bash
./gradlew assembleDebug          # debug APK
./gradlew installDebug           # build and install on a connected device
./gradlew test                   # unit tests (JVM)
./gradlew connectedAndroidTest   # instrumented tests (device or emulator)
```

The debug APK lands in `app/build/outputs/apk/debug/`.

## Signing

Debug builds are signed with `debug.keystore` in this directory. Release builds
read the upload keystore from the environment so no key material is committed:

| Variable | Meaning |
| --- | --- |
| `KEYSTORE_PATH` | path to the keystore (defaults to `my-upload-key.jks`) |
| `STORE_PASSWORD` | keystore password |
| `KEY_ALIAS` | key alias, `upload` |
| `KEY_PASSWORD` | key password |

## Google Drive sync

Sync needs a `google-services.json` from your own Google Cloud project:

1. Create a project in the [Google Cloud Console](https://console.cloud.google.com/)
2. Enable the **Google Drive API**
3. Create an OAuth client of type **Android**
4. Register the app package name and the SHA-1 of the signing key that builds
   the app
5. Download the JSON and save it as `app/google-services.json`

Without that file the build still succeeds and the diary works; only the sync
buttons are unavailable. The app requests the `drive.file` scope, so it can only
reach files it created itself.

## Layout

```
android/
├── app/
│   └── src/main/java/com/example/
│       ├── MainActivity.kt
│       ├── analysis/          word counts and statistics
│       ├── biometric/         biometric prompt
│       ├── crypto/            AES-256-GCM key wrapping
│       ├── model/             entry model and word counting
│       ├── storage/           SQLite storage
│       ├── sync/              Google Drive sync
│       ├── ui/                Compose screens, dialogs, theme
│       └── viewmodel/         app state
├── gradle/libs.versions.toml  dependency versions
└── build.gradle.kts
```

See the [repository README](../README.md) for the desktop client and the shared
data format.
