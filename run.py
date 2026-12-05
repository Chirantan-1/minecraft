import argparse
import shutil
import subprocess
import zipfile
from pathlib import Path
import os
import sys

parser = argparse.ArgumentParser()
parser.add_argument("jar")
parser.add_argument("txt", nargs="?")
parser.add_argument("--version")
parser.add_argument("--java", type=int)
parser.add_argument("--vineflower")
parser.add_argument("--minecraft", default=os.path.expandvars(r"%APPDATA%\.minecraft"))
args = parser.parse_args()

jar = Path(args.jar).resolve()

if not jar.is_file():
    sys.exit(f"JAR not found: {jar}")

txt = Path(args.txt).resolve() if args.txt else None

compile_mode = bool(txt and args.java and args.vineflower)

if compile_mode and not txt.is_file():
    sys.exit(f"TXT not found: {txt}")

work = Path("build").resolve()
extracted = work / "extracted"
decompiled = work / "decompiled"
a = work / "compile"
out = a / "out"

if not extracted.exists():
    print("[1/7] Extracting JAR...")
    extracted.mkdir(parents=True)

    with zipfile.ZipFile(jar) as z:
        z.extractall(extracted)
else:
    print("[1/7] Skipping extraction...")

if not decompiled.exists():
    print("[2/7] Decompiling JAR...")

    if not args.vineflower:
        sys.exit("Vineflower is required for decompilation.")

    vineflower = Path(args.vineflower).resolve()

    if not vineflower.is_file():
        sys.exit(f"Vineflower not found: {vineflower}")

    decompiled.mkdir(parents=True)

    subprocess.run([
        "java", "-jar", str(vineflower),
        str(jar), str(decompiled)
    ], check=True)
else:
    print("[2/7] Skipping decompilation...")

if not compile_mode:
    print(f"\nDecompiled files: {decompiled}")
    sys.exit(0)

files = [
    line.strip().replace("\\", "/")
    for line in txt.read_text(encoding="utf-8").splitlines()
    if line.strip()
]

if not files:
    sys.exit("No Java files listed in TXT")

for file in files:
    if not file.endswith(".java"):
        sys.exit(f"Invalid Java filename: {file}")

    if not (decompiled / file).is_file():
        sys.exit(f"Source file not found: {decompiled / file}")

print("[3/7] Preparing compilation...")

if a.exists():
    shutil.rmtree(a)

a.mkdir(parents=True)
out.mkdir(parents=True)

classpath = [str(jar), str(extracted)]

if args.version:
    mc = Path(args.minecraft)
    version_jar = mc / "versions" / args.version / f"{args.version}.jar"

    if not version_jar.is_file():
        sys.exit(f"Minecraft version JAR not found: {version_jar}")

    classpath.append(str(version_jar))
    classpath += [str(p.resolve()) for p in (mc / "libraries").rglob("*.jar")]

dependencies = Path("dependencies")

if dependencies.exists():
    classpath += [str(p.resolve()) for p in dependencies.rglob("*.jar")]

sources = [decompiled / file for file in files]

args_file = a / "javac.args"

javac_args = [
    "-classpath",
    ";".join(classpath),
    "-sourcepath",
    "",
    "-proc:none",
    "-encoding",
    "UTF-8",
    "--release",
    str(args.java),
    "-d",
    str(out.resolve())
]

javac_args += [str(p.resolve()) for p in sources]

args_file.write_text(
    "\n".join(
        '"' + str(arg).replace("\\", "/") + '"'
        if " " in str(arg) or ";" in str(arg) else str(arg)
        for arg in javac_args
    ),
    encoding="utf-8"
)

print("[4/7] Compiling...")

subprocess.run([
    "javac",
    "@" + str(args_file.resolve())
], check=True)

print("[5/7] Replacing compiled classes...")

classes = list(out.rglob("*.class"))

if not classes:
    sys.exit("Compilation produced no class files")

for class_file in classes:
    relative = class_file.relative_to(out)
    destination = extracted / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(class_file, destination)
    print(f"Replaced: {relative}")

print("[6/7] Repacking JAR...")

output_jar = jar.with_name(jar.stem + "-modified.jar")

with zipfile.ZipFile(output_jar, "w", zipfile.ZIP_DEFLATED) as z:
    for file in extracted.rglob("*"):
        if not file.is_file():
            continue

        relative = file.relative_to(extracted).as_posix()

        if relative.upper().startswith("META-INF/") and relative.upper().endswith((".SF", ".RSA", ".DSA", ".EC")):
            continue

        z.write(file, relative)

print("[7/7] Verifying JAR...")

with zipfile.ZipFile(output_jar) as z:
    bad = z.testzip()

if bad:
    sys.exit(f"JAR verification failed: {bad}")

print(f"\nDone: {output_jar}")