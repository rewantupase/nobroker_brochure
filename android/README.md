# NoBroker Brochure for Android

The Brochure Studio website (`web/`) bundled in an Android app (WebView). Same features as the website: Upload Excel or the
importer .zip, photos, Text editing, six designs, Download PDF / HTML / Excel. Files are saved to the phone's **Downloads**.
Needs internet for the libraries the studio loads (Excel reader, PDF maker).

Download: https://github.com/rewantupase/nobroker_brochure/releases/tag/android-latest (`NoBrokerBrochure.apk`).
Open it on the phone; Android asks to allow installing apps from the browser/files app the first time.
It is rebuilt by `.github/workflows/android-app.yml` on every push that changes `web/` or `android/`.

The apk is signed with a debug key that changes per build, so installing a newer build may need uninstalling the old app first.
For updates over the top (and the Play Store) the app needs a fixed release key: create one with `keytool`, store it as a GitHub
secret and switch the workflow to `assembleRelease` with signing.

Build locally (Android Studio or Android SDK + Gradle 8.9, JDK 17): `gradle -p android assembleDebug`.
