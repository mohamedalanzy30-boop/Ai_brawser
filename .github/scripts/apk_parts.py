"""What the libraries add to the app's manifest: nothing may run in the app that is not the app's own.

A library's AAR can bring a provider, service, receiver or screen that Android starts by itself. ONNX Runtime 1.29 brought
ai.onnxruntime.TelemetryInitializer that way: it sent the phone's ANDROID_ID, its hardware and the models it ran to Microsoft,
against docs/privacy.md. media-engine's manifest takes it out; this fails the build on any other that comes with an upgrade.

usage: apk_parts.py <app.apk> <aapt2>
"""
import re
import subprocess
import sys

OWN = "com.aib."
KINDS = {"provider", "service", "receiver", "activity", "activity-alias"}


def parts(tree):
    """(kind, class) of every component in the text of `aapt2 dump xmltree`."""
    found, kind = [], None
    for line in tree.splitlines():
        element = re.match(r"\s*E: ([\w-]+)", line)
        if element:
            kind = element.group(1) if element.group(1) in KINDS else None
            continue
        name = re.match(r'\s*A: \S*android:name\S*="([^"]+)"', line)
        if kind and name:
            found.append((kind, name.group(1)))
            kind = None
    return found


def main():
    apk, aapt2 = sys.argv[1:]
    found = parts(subprocess.run([aapt2, "dump", "xmltree", "--file", "AndroidManifest.xml", apk], check=True, capture_output=True, text=True).stdout)
    foreign = [p for p in found if not p[1].startswith(OWN)]
    if not found:
        sys.exit("no component read from the manifest: aapt2 prints it differently now")
    for kind, name in foreign:
        print(f"::error::a library adds the {kind} {name} to the app: read what it does, then take it out in the manifest (tools:node=\"remove\") or name it here")
    print(f"Manifest: {len(found)} components, {len(foreign)} of them from libraries")
    sys.exit(1 if foreign else 0)


if __name__ == "__main__":
    main()
