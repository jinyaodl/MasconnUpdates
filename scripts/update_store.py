#!/usr/bin/env python3
import os
import sys
import json
import argparse
import subprocess
import shutil
import xml.etree.ElementTree as ET
from datetime import datetime

APKTOOL_JAR = "/Users/yangshao/.apklab/apktool_3.0.2.jar"
DPI_PRIORITY = ['xxxhdpi', 'xxhdpi', 'xhdpi', 'hdpi', 'tvdpi', 'mdpi', 'ldpi', 'nodpi', 'anydpi']
IMAGE_EXTENSIONS = ['.png', '.webp', '.jpg', '.jpeg']

def find_icon(temp_dir, icon_attr):
    """Searches for the highest resolution icon file matching the icon attribute."""
    if not icon_attr or not icon_attr.startswith("@"):
        return None

    parts = icon_attr[1:].split("/", 1)
    if len(parts) != 2:
        return None
    res_type, res_name = parts

    res_dir = os.path.join(temp_dir, "res")
    if not os.path.exists(res_dir):
        return None

    candidates = []

    # Helper to rank folders by DPI
    def get_dpi_rank(folder_name):
        for i, dpi in enumerate(DPI_PRIORITY):
            if f"-{dpi}" in folder_name:
                return i
        return len(DPI_PRIORITY)

    # 1. Search in exact matching folders (e.g. res_type-*) or root res_type folder
    for folder in os.listdir(res_dir):
        if folder.startswith(f"{res_type}-") or folder == res_type:
            folder_path = os.path.join(res_dir, folder)
            if not os.path.isdir(folder_path):
                continue
            for ext in IMAGE_EXTENSIONS:
                file_path = os.path.join(folder_path, f"{res_name}{ext}")
                if os.path.exists(file_path):
                    candidates.append((folder, file_path))

    if candidates:
        candidates.sort(key=lambda x: get_dpi_rank(x[0]))
        return candidates[0][1]

    # 2. If not found, look for round version as fallback
    round_name = f"{res_name}_round"
    for folder in os.listdir(res_dir):
        if folder.startswith(f"{res_type}-") or folder == res_type:
            folder_path = os.path.join(res_dir, folder)
            if not os.path.isdir(folder_path):
                continue
            for ext in IMAGE_EXTENSIONS:
                file_path = os.path.join(folder_path, f"{round_name}{ext}")
                if os.path.exists(file_path):
                    candidates.append((folder, file_path))

    if candidates:
        candidates.sort(key=lambda x: get_dpi_rank(x[0]))
        return candidates[0][1]

    # 3. If still not found, look for foreground version as fallback (common for adaptive icons)
    fg_name = f"{res_name}_foreground"
    for folder in os.listdir(res_dir):
        if folder.startswith("drawable-") or folder.startswith("mipmap-") or folder in ["drawable", "mipmap"]:
            folder_path = os.path.join(res_dir, folder)
            if not os.path.isdir(folder_path):
                continue
            for ext in IMAGE_EXTENSIONS:
                file_path = os.path.join(folder_path, f"{fg_name}{ext}")
                if os.path.exists(file_path):
                    candidates.append((folder, file_path))

    if candidates:
        candidates.sort(key=lambda x: get_dpi_rank(x[0]))
        return candidates[0][1]

    # 4. Fallback search: look for any image containing the resource name in 'res'
    for root_dir, dirs, files in os.walk(res_dir):
        for f in files:
            name, ext = os.path.splitext(f)
            if res_name in name and ext.lower() in IMAGE_EXTENSIONS:
                folder = os.path.basename(root_dir)
                candidates.append((folder, os.path.join(root_dir, f)))

    if candidates:
        candidates.sort(key=lambda x: get_dpi_rank(x[0]))
        return candidates[0][1]

    # 5. Last resort: look for common app icon filenames in 'res'
    for fallback_name in ["ic_launcher", "icon", "app_icon", "logo"]:
        for root_dir, dirs, files in os.walk(res_dir):
            for f in files:
                name, ext = os.path.splitext(f)
                if name == fallback_name and ext.lower() in IMAGE_EXTENSIONS:
                    folder = os.path.basename(root_dir)
                    candidates.append((folder, os.path.join(root_dir, f)))

        if candidates:
            candidates.sort(key=lambda x: get_dpi_rank(x[0]))
            return candidates[0][1]

    return None

def extract_metadata(apk_path, temp_dir="./temp_apk_decoded", extract_icon_dir=None):
    """Decodes the APK and extracts package_name, version_code, version_name, and app_name."""
    if not os.path.exists(APKTOOL_JAR):
        print(f"Error: apktool jar not found at {APKTOOL_JAR}", file=sys.stderr)
        sys.exit(1)

    # Ensure temp_dir is clean
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
    os.makedirs(temp_dir, exist_ok=True)

    print(f"Decoding {apk_path} with apktool...")
    try:
        subprocess.run(
            ["java", "-jar", APKTOOL_JAR, "d", "-f", "--no-src", "-o", temp_dir, apk_path],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE
        )
    except subprocess.CalledProcessError as e:
        print(f"Error: Failed to decode APK: {e.stderr.decode()}", file=sys.stderr)
        sys.exit(1)

    # 1. Parse apktool.yml for version info
    apktool_yml_path = os.path.join(temp_dir, "apktool.yml")
    if not os.path.exists(apktool_yml_path):
        print("Error: apktool.yml not found in decoded output.", file=sys.stderr)
        sys.exit(1)

    version_code = None
    version_name = None
    with open(apktool_yml_path, "r", encoding="utf-8") as f:
        in_version_info = False
        for line in f:
            stripped = line.strip()
            if stripped.startswith("versionInfo:"):
                in_version_info = True
            elif in_version_info and stripped.startswith("versionCode:"):
                version_code = int(stripped.split(":", 1)[1].strip())
            elif in_version_info and stripped.startswith("versionName:"):
                version_name = stripped.split(":", 1)[1].strip().strip("'\"")
            elif in_version_info and not line.startswith("  ") and stripped:
                in_version_info = False

    # 2. Parse AndroidManifest.xml for package, app label, and icon
    manifest_path = os.path.join(temp_dir, "AndroidManifest.xml")
    if not os.path.exists(manifest_path):
        print("Error: AndroidManifest.xml not found in decoded output.", file=sys.stderr)
        sys.exit(1)

    try:
        tree = ET.parse(manifest_path)
        root = tree.getroot()
    except Exception as e:
        print(f"Error: Failed to parse AndroidManifest.xml: {e}", file=sys.stderr)
        sys.exit(1)

    package_name = root.attrib.get("package")
    if not package_name:
        print("Error: Package name not found in AndroidManifest.xml", file=sys.stderr)
        sys.exit(1)

    app_label = None
    icon_attr = None
    application = root.find("application")
    if application is not None:
        app_label = application.attrib.get("{http://schemas.android.com/apk/res/android}label")
        icon_attr = application.attrib.get("{http://schemas.android.com/apk/res/android}icon")

    # Resolve app_label if it points to a string resource
    app_name = app_label
    if app_label and app_label.startswith("@string/"):
        string_name = app_label.split("/", 1)[1]
        strings_path = os.path.join(temp_dir, "res", "values", "strings.xml")
        if os.path.exists(strings_path):
            try:
                strings_tree = ET.parse(strings_path)
                for string_elem in strings_tree.getroot().findall("string"):
                    if string_elem.attrib.get("name") == string_name:
                        app_name = "".join(string_elem.itertext()).strip()
                        break
            except Exception as e:
                print(f"Warning: Failed to parse strings.xml: {e}", file=sys.stderr)

    # Locate and copy icon file if requested
    icon_filename = None
    if extract_icon_dir and icon_attr:
        os.makedirs(extract_icon_dir, exist_ok=True)
        icon_src_path = find_icon(temp_dir, icon_attr)
        if icon_src_path:
            ext = os.path.splitext(icon_src_path)[1]
            icon_filename = f"icon{ext}"
            icon_dest_path = os.path.join(extract_icon_dir, icon_filename)
            shutil.copy2(icon_src_path, icon_dest_path)
            print(f"Copied icon from {icon_src_path} to {icon_dest_path}")
        else:
            print("Warning: Icon file not found in resources.", file=sys.stderr)

    # Clean up temp_dir
    shutil.rmtree(temp_dir)

    result = {
        "package_name": package_name,
        "version_code": version_code,
        "version_name": version_name,
        "app_name": app_name or package_name
    }
    if extract_icon_dir:
        result["icon_filename"] = icon_filename

    return result

def update_store_json(store_path, package_name, app_name, version_code, version_name, download_url, sha256_checksum, icon_url=None):
    """Updates or inserts an entry in store.json."""
    if not os.path.exists(store_path):
        data = []
    else:
        with open(store_path, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
            except Exception as e:
                print(f"Error: Failed to parse store.json: {e}", file=sys.stderr)
                sys.exit(1)

    publish_date = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

    # Find existing entry
    found = False
    for entry in data:
        if entry.get("package_name") == package_name:
            entry["version_code"] = int(version_code)
            entry["version_name"] = str(version_name)
            entry["download_url"] = download_url
            entry["sha256_checksum"] = sha256_checksum
            entry["publish_date"] = publish_date
            entry["app_name"] = app_name
            if icon_url:
                entry["icon_url"] = icon_url
            found = True
            break

    if not found:
        # Create a new entry
        new_entry = {
            "package_name": package_name,
            "app_name": app_name,
            "version_code": int(version_code),
            "version_name": str(version_name),
            "download_url": download_url,
            "sha256_checksum": sha256_checksum,
            "is_force_update": False,
            "is_downgrade_allowed": False,
            "release_notes": f"Automated release for {app_name}",
            "publish_date": publish_date,
            "product_ids": [],
            "product_id_regex": ".*",
            "excluded_product_ids": [],
            "icon_url": icon_url or ""
        }
        data.append(new_entry)

    # Write back
    with open(store_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")  # Ensure trailing newline

    print(f"Successfully updated {store_path} for {package_name} (version {version_name}, code {version_code}).")

def main():
    parser = argparse.ArgumentParser(description="Extract APK metadata and update store.json")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Extract command
    extract_parser = subparsers.add_parser("extract", help="Extract metadata from an APK")
    extract_parser.add_argument("apk_path", help="Path to the APK file")
    extract_parser.add_argument("--temp-dir", default="./temp_apk_decoded", help="Temporary directory for decoding")
    extract_parser.add_argument("--extract-icon-dir", default=None, help="Directory to copy the icon file to")

    # Update command
    update_parser = subparsers.add_parser("update", help="Update store.json with APK metadata")
    update_parser.add_argument("store_path", help="Path to store.json")
    update_parser.add_argument("--package", required=True, help="Package name")
    update_parser.add_argument("--name", required=True, help="App name")
    update_parser.add_argument("--version-code", required=True, type=int, help="Version code")
    update_parser.add_argument("--version-name", required=True, help="Version name")
    update_parser.add_argument("--download-url", required=True, help="Download URL")
    update_parser.add_argument("--sha256", required=True, help="SHA256 checksum")
    update_parser.add_argument("--icon-url", default=None, help="Icon URL")

    args = parser.parse_args()

    if args.command == "extract":
        metadata = extract_metadata(args.apk_path, args.temp_dir, args.extract_icon_dir)
        print(json.dumps(metadata, indent=2))
    elif args.command == "update":
        update_store_json(
            args.store_path,
            args.package,
            args.name,
            args.version_code,
            args.version_name,
            args.download_url,
            args.sha256,
            args.icon_url
        )

if __name__ == "__main__":
    main()
