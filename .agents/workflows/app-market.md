---
description: Automate GitHub app release, APK upload, and store.json metadata update using APKLab
---

This workflow automates the process of creating a GitHub release for an application (APK) using APKLab metadata extraction and updating the local `jsons/store.json` metadata.

// turbo-all

### Metadata & Icon Extraction

1. **Extract Metadata and Icon via APKLab**
   Run the helper script on the APK to extract metadata and the icon:
   `python3 scripts/update_store.py extract dist/[FILENAME] --extract-icon-dir dist`
   
   From the JSON output, extract the following values:
   - `PACKAGE_NAME`: Value of `package_name` (e.g., `com.google.android.youtube.tv`)
   - `VERSION_CODE`: Value of `version_code` (e.g., `530304320`)
   - `VERSION_NAME`: Value of `version_name` (e.g., `5.30.304`)
   - `APP_NAME`: Value of `app_name` (e.g., `YouTube`)
   - `ICON_FILENAME`: Value of `icon_filename` (e.g., `icon.png` or `null` if not found)

2. **Set Version Tag**
   Set `VERSION_TAG`: Use `app/[APP_NAME]/[VERSION_CODE]` (e.g., `app/YouTube/530304320`).

3. **Calculate SHA256 Checksum**
   Run `shasum -a 256 "dist/[FILENAME]" | cut -d' ' -f1` to compute the SHA256 checksum of the local APK file.

4. **Create GitHub Release**
   Run `gh release create [VERSION_TAG] -R 61160306/storeupdate --title "[APP_NAME] [VERSION_CODE]" --notes "Automated release for [APP_NAME]"` in the repository.

5. **Upload App & Icon Assets**
   - Run `gh release upload [VERSION_TAG] "dist/[FILENAME]" -R 61160306/storeupdate` to attach the APK to the release.
   - If `ICON_FILENAME` is not null, run `gh release upload [VERSION_TAG] "dist/[ICON_FILENAME]" -R 61160306/storeupdate` to attach the icon to the release.

6. **Retrieve Download URLs**
   - Run `gh release view [VERSION_TAG] -R 61160306/storeupdate --json assets --jq '.assets[] | select(.name=="[FILENAME]") | .url'` to get the public APK download URL.
   - If `ICON_FILENAME` is not null, run `gh release view [VERSION_TAG] -R 61160306/storeupdate --json assets --jq ".assets[] | select(.name==\"[ICON_FILENAME]\") | .url"` to get the public icon download URL.

7. **Update store.json**
   Run the helper script to update the entry in `jsons/store.json`:
   - If icon is present:
     `python3 scripts/update_store.py update jsons/store.json --package "[PACKAGE_NAME]" --name "[APP_NAME]" --version-code "[VERSION_CODE]" --version-name "[VERSION_NAME]" --download-url "[DOWNLOAD_URL]" --sha256 "[SHA256]" --icon-url "[ICON_URL]"`
   - If icon is not present:
     `python3 scripts/update_store.py update jsons/store.json --package "[PACKAGE_NAME]" --name "[APP_NAME]" --version-code "[VERSION_CODE]" --version-name "[VERSION_NAME]" --download-url "[DOWNLOAD_URL]" --sha256 "[SHA256]"`

8. **Verify and Commit**
   - Run `jq . jsons/store.json` to verify JSON syntax.
   - Run `git add jsons/store.json && git commit -m "chore: release market app [VERSION_TAG]"`

9. **Cleanup**
   - Run `rm dist/[FILENAME]` to remove the local APK binary.
   - If `ICON_FILENAME` is not null, run `rm dist/[ICON_FILENAME]` to remove the local icon file.
