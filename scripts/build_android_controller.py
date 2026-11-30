# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Build the MultiPak Android Controller app with Android SDK 33+ and JDK 17.

Pass --java-home, --build-tools, --android-jar and a persistent --keystore.
The signing key is kept outside the repository; use the same key for upgrades.
The keystore password is read from MULTIPAK_KEYSTORE_PASSWORD.
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path


def source_digest(source):
    """Identify all controller inputs independently of APK timestamps and signing keys."""
    digest = hashlib.sha256()
    for path in sorted(source.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(source).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("java-home", "build-tools", "android-jar", "keystore"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument(
        "--output", type=Path, help="Write a test APK without replacing the bundled APK"
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    source = root / "android/controller"
    output = args.output or root / "third_party/waydroid/assets/multipak-controller.apk"
    output.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "JAVA_HOME": str(args.java_home)}
    env["PATH"] = str(args.java_home / "bin") + os.pathsep + env["PATH"]
    if not env.get("MULTIPAK_KEYSTORE_PASSWORD"):
        raise SystemExit("Set MULTIPAK_KEYSTORE_PASSWORD for the existing signing key")
    digest = source_digest(source)

    def run(*command):
        subprocess.run([str(part) for part in command], check=True, env=env)

    with tempfile.TemporaryDirectory(prefix="multipak-controller-") as temp:
        build = Path(temp)
        classes = build / "classes"
        classes.mkdir()
        run(args.build_tools / "aapt2", "compile", "--dir", source / "res", "-o", build / "res.zip")
        run(
            args.build_tools / "aapt2",
            "link",
            "-I",
            args.android_jar,
            "--manifest",
            source / "AndroidManifest.xml",
            "-o",
            build / "unsigned.apk",
            build / "res.zip",
        )
        run(
            args.java_home / "bin/javac",
            "--release",
            "8",
            "-classpath",
            args.android_jar,
            "-d",
            classes,
            *sorted((source / "src").rglob("*.java")),
        )
        run(
            args.build_tools / "d8",
            "--min-api",
            "26",
            "--lib",
            args.android_jar,
            "--output",
            build,
            *sorted(classes.rglob("*.class")),
        )
        with zipfile.ZipFile(build / "unsigned.apk", "a", zipfile.ZIP_DEFLATED) as archive:
            archive.write(build / "classes.dex", "classes.dex")
            archive.writestr("assets/multipak-source.sha256", digest + "\n")
        run(args.build_tools / "zipalign", "-f", "4", build / "unsigned.apk", build / "aligned.apk")
        run(
            args.build_tools / "apksigner",
            "sign",
            "--ks",
            args.keystore,
            "--ks-pass",
            "env:MULTIPAK_KEYSTORE_PASSWORD",
            # Android installs the app from the APK alone; no .idsig file beside it.
            "--v4-signing-enabled",
            "false",
            "--out",
            build / "signed.apk",
            build / "aligned.apk",
        )
        run(args.build_tools / "apksigner", "verify", build / "signed.apk")
        if source_digest(source) != digest:
            raise RuntimeError("Controller sources changed during compilation")
        with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as stream:
            temporary = Path(stream.name)
        try:
            shutil.copyfile(build / "signed.apk", temporary)
            temporary.chmod(0o644)
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)
    print(output)


if __name__ == "__main__":
    main()
