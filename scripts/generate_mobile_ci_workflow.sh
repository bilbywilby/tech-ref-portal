#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
PKG_DIR="$ROOT_DIR/packages/enterprise-secure-mobile-skeleton"
WORKFLOW_DIR="$ROOT_DIR/.github/workflows"
WORKFLOW_FILE="$WORKFLOW_DIR/mobile-skeleton.yml"

if [ ! -d "$PKG_DIR" ]; then
  printf 'Error: package directory missing: %s\n' "$PKG_DIR" >&2
  exit 1
fi

mkdir -p "$WORKFLOW_DIR"

cat << 'INNER' > "$WORKFLOW_FILE"
name: Enterprise Secure Mobile Skeleton

on:
  push:
    branches: [main]
    paths:
      - "packages/enterprise-secure-mobile-skeleton/**"
      - "scripts/verify_mobile_skeleton.sh"
      - ".github/workflows/mobile-skeleton.yml"
  pull_request:
    branches: [main]
    paths:
      - "packages/enterprise-secure-mobile-skeleton/**"
      - "scripts/verify_mobile_skeleton.sh"
      - ".github/workflows/mobile-skeleton.yml"

jobs:
  verify-and-test:
    runs-on: ubuntu-latest
    defaults:
      run:
        shell: bash

    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Verify package manifest and file hygiene
        env:
          RUN_GRADLE: "0"
        run: |
          sh "${GITHUB_WORKSPACE}/scripts/verify_mobile_skeleton.sh" "${GITHUB_WORKSPACE}"

      - name: Set up JDK 17
        uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: "17"
          cache: gradle

      - name: Set up Android SDK API 35
        uses: android-actions/setup-android@v3
        with:
          api-level: 35

      - name: Run manifest, ArchUnit, and module unit tests
        run: |
          sh "${GITHUB_WORKSPACE}/scripts/verify_mobile_skeleton.sh" "${GITHUB_WORKSPACE}"
INNER

chmod 0600 "$WORKFLOW_FILE"

tmp_manifest="$(mktemp "$PKG_DIR/.MANIFEST.sha256.XXXXXX")"
(
  cd "$PKG_DIR"
  find . -type f ! -name 'MANIFEST.sha256' ! -name '.MANIFEST.sha256.*' | LC_ALL=C sort | xargs sha256sum > "$tmp_manifest"
)
chmod 0600 "$tmp_manifest"
mv -f "$tmp_manifest" "$PKG_DIR/MANIFEST.sha256"
printf 'Updated %s\n' "$PKG_DIR/MANIFEST.sha256"
