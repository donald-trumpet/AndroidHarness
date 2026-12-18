#!/usr/bin/env python3
"""lite13 build: size-reduced AndroidHarness APK."""
import os
import pathlib
import re
import shutil
import subprocess
import sys

MODE = (sys.argv[1] if len(sys.argv) > 1 else "recon").strip()
ROOT = pathlib.Path(__file__).resolve().parents[1]
REPORT = ROOT / "lite13-report.txt"

STUB_IMAGETEXT = '''package com.androidharness.app.data

import android.graphics.Bitmap
import com.androidharness.app.core.ChatMessage
import com.androidharness.app.core.ImageRef

/** Stub for the lite build: on-device OCR (ML Kit) is removed to save space. */
class ImageText(private val store: ImageStore) {
    suspend fun read(bitmap: Bitmap): String? = null
    suspend fun forMessages(messages: List<ChatMessage>): (ImageRef) -> String? = { null }
    companion object {
        fun block(label: String, text: String): String =
            "[Image reading is unavailable in this build. The model cannot see images.]"
    }
}
'''


def add(line=""):
    global rep
    rep.append(str(line))


def sh(cmd):
    r = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def recon():
    global rep
    rep = []
    add("# lite13 recon")
    add("## asset sizes (KiB)")
    add(sh("du -sk app/src/main/assets/* 2>/dev/null | sort -rn | head -25"))
    add("## mlkit call sites")
    add(sh("grep -rn 'com.google.mlkit' app/src/main/java 2>/dev/null | head -20"))
    add("## editor-tools refs")
    add(sh("grep -rn 'editor-tools' app/src/main/java 2>/dev/null | head -20"))
    add("## learn guide refs")
    add(sh("grep -rn 'learn/guide' app/src/main/java 2>/dev/null | head -20"))
    add("## terminal refs")
    add(sh("grep -rn 'com.termux' app/src/main 2>/dev/null | head -20"))
    add("## ImageText refs")
    add(sh("grep -rn 'ImageText' app/src 2>/dev/null | head -20"))
    REPORT.write_text("\n".join(rep) + "\n")
    print("\n".join(rep))
    print("REPORT WRITTEN", REPORT)


def delete_tree(rel):
    p = ROOT / rel
    if p.is_dir():
        shutil.rmtree(p, ignore_errors=True)
    elif p.is_file():
        p.unlink(missing_ok=True)


def modify_file(rel, old, new):
    p = ROOT / rel
    if not p.exists():
        print(f"  SKIP (missing): {rel}")
        return False
    text = p.read_text()
    if old not in text:
        print(f"  SKIP (pattern not found): {rel}")
        return False
    p.write_text(text.replace(old, new, 1))
    print(f"  MODIFIED: {rel}")
    return True


def apply_reductions():
    print("=== Applying reductions ===")

    image_text_path = ROOT / "app/src/main/java/com/androidharness/app/data/ImageText.kt"
    image_text_path.parent.mkdir(parents=True, exist_ok=True)
    image_text_path.write_text(STUB_IMAGETEXT)
    print("  REPLACED: ImageText.kt with stub")

    modify_file("app/build.gradle.kts",
                '    implementation(libs.mlkit.text.recognition)\n',
                '')

    delete_tree("app/src/main/assets/editor-tools/engine.js")
    print("  DELETED: engine.js")
    delete_tree("app/src/main/assets/richtext/mermaid")
    print("  DELETED: mermaid/")
    delete_tree("app/src/main/assets/richtext/katex")
    print("  DELETED: katex/")

    learn_dir = ROOT / "app/src/main/assets/learn"
    if learn_dir.exists():
        count = 0
        for p in learn_dir.iterdir():
            if p.is_file() and p.name != "guide.json" and p.name.startswith("guide-"):
                p.unlink()
                count += 1
        print(f"  DELETED: {count} non-English learn guides")

    old = '''/** Locales that ship as guide-<language>.json next to the English guide. */
private val directGuideLanguages = setOf(
    "ru", "ar", "fa", "de", "es", "ja", "si", "vi", "tr", "ms", "th",
    "fr", "hi", "ko", "ta", "bn",
)

/** The bundled guide for [locale], or null when English is the right choice. */
internal fun learnGuideAsset(locale: Locale): String? = when {
    locale.language == "zh" ->
        if (locale.script == "Hant" || locale.country in setOf("TW", "HK", "MO")) {
            "learn/guide-zh-Hant.json"
        } else {
            "learn/guide-zh-CN.json"
        }
    locale.language == "pt" -> "learn/guide-pt-BR.json"
    locale.language == "id" || locale.language == "in" -> "learn/guide-id.json"
    locale.language == "fil" || locale.language == "tl" -> "learn/guide-fil.json"
    locale.language in directGuideLanguages -> "learn/guide-${locale.language}.json"
    else -> null
}'''
    new = '''/** Only English guide is bundled in this build. */
internal fun learnGuideAsset(locale: Locale): String? = null'''
    modify_file("app/src/main/java/com/androidharness/app/ui/learn/LearnGuideAssets.kt", old, new)

    modify_file("app/build.gradle.kts",
                'applicationId = "com.androidharness.app"',
                'applicationId = "com.androidharness.app.lite13"')

    terminal_screen = ROOT / "app/src/main/java/com/androidharness/app/ui/terminal/TerminalScreen.kt"
    if terminal_screen.exists():
        text = terminal_screen.read_text()
        old_start = '''@Composable
fun TerminalScreen(
    container: AppContainer,
    onBack: () -> Unit,
    sessionId: String? = null,
    projectId: String? = null,
) {
    val uiContext = androidx.compose.ui.platform.LocalContext.current'''
        new_start = '''@Composable
fun TerminalScreen(
    container: AppContainer,
    onBack: () -> Unit,
    sessionId: String? = null,
    projectId: String? = null,
) {
    val uiContext = androidx.compose.ui.platform.LocalContext.current
    // Lite build: the embedded terminal is removed; launch the user's Termux app instead.
    androidx.compose.runtime.LaunchedEffect(Unit) {
        try {
            val intent = android.content.Intent(android.content.Intent.ACTION_MAIN).apply {
                setPackage("com.termux")
                addCategory(android.content.Intent.CATEGORY_LAUNCHER)
                flags = android.content.Intent.FLAG_ACTIVITY_NEW_TASK
            }
            uiContext.startActivity(intent)
        } catch (e: Exception) {
            android.widget.Toast.makeText(uiContext, "Termux is not installed. Install it from the workspace.", android.widget.Toast.LENGTH_LONG).show()
        }
        onBack()
    }
    return'''
        if old_start in text:
            terminal_screen.write_text(text.replace(old_start, new_start, 1))
            print("  MODIFIED: TerminalScreen.kt (Termux launch)")
        else:
            print("  SKIP: TerminalScreen.kt start pattern not found")

    # 7. Keyboard changes in MessageComposer.kt
    mc = ROOT / "app/src/main/java/com/androidharness/app/ui/chat/components/MessageComposer.kt"
    if mc.exists():
        text = mc.read_text()
        # 7a. Add LocalSoftwareKeyboardController import
        old_import = "import androidx.compose.ui.platform.LocalFocusManager"
        new_import = "import androidx.compose.ui.platform.LocalFocusManager\nimport androidx.compose.ui.platform.LocalSoftwareKeyboardController"
        if old_import in text:
            text = text.replace(old_import, new_import, 1)
            print("  MODIFIED: MessageComposer.kt (added keyboard controller import)")
        # 7b. Add keyboardController val after haptics
        old_haptics = "    val haptics = LocalHapticFeedback.current"
        new_haptics = "    val haptics = LocalHapticFeedback.current\n    val keyboardController = LocalSoftwareKeyboardController.current"
        if old_haptics in text:
            text = text.replace(old_haptics, new_haptics, 1)
            print("  MODIFIED: MessageComposer.kt (added keyboardController val)")
        # 7c. Change capitalization to None
        old_cap = "                            capitalization = KeyboardCapitalization.Sentences,"
        new_cap = "                            capitalization = KeyboardCapitalization.None,"
        if old_cap in text:
            text = text.replace(old_cap, new_cap, 1)
            print("  MODIFIED: MessageComposer.kt (capitalization None)")
        # 7d. Add Enter key fallback in onPreviewKeyEvent
        old_enter = """                            .onPreviewKeyEvent { event ->
                                if (desktopInput && !event.isCtrlPressed && event.key == Key.Tab) {
                                    if (event.type == KeyEventType.KeyDown) focusManager.moveFocus(
                                        if (event.isShiftPressed) FocusDirection.Previous else FocusDirection.Next)
                                    true
                                } else if (desktop && event.isCtrlPressed && (event.key == Key.Enter || event.key == Key.NumPadEnter)) {
                                    if (event.type == KeyEventType.KeyUp && canSend && sendAllowed) onSend()
                                    true
                                } else false
                            },"""
        new_enter = """                            .onPreviewKeyEvent { event ->
                                if (desktopInput && !event.isCtrlPressed && event.key == Key.Tab) {
                                    if (event.type == KeyEventType.KeyDown) focusManager.moveFocus(
                                        if (event.isShiftPressed) FocusDirection.Previous else FocusDirection.Next)
                                    true
                                } else if (desktop && event.isCtrlPressed && (event.key == Key.Enter || event.key == Key.NumPadEnter)) {
                                    if (event.type == KeyEventType.KeyUp && canSend && sendAllowed) onSend()
                                    true
                                } else if (event.type == KeyEventType.KeyUp && event.key == Key.Enter) {
                                    // Mobile Enter: send if there's content, otherwise close keyboard (Back fallback).
                                    if (canSend && sendAllowed) {
                                        onSend()
                                        true
                                    } else {
                                        keyboardController?.hide()
                                        focusManager.clearFocus()
                                        true
                                    }
                                } else false
                            },"""
        if old_enter in text:
            text = text.replace(old_enter, new_enter, 1)
            print("  MODIFIED: MessageComposer.kt (Enter key fallback)")
        else:
            print("  SKIP: MessageComposer.kt Enter pattern not found")
        mc.write_text(text)

    for kt in ROOT.rglob("*.kt"):
        text = kt.read_text()
        if "/* ImageText removed */ (" in text:
            text = text.replace("/* ImageText removed */ (", "ImageText(")
            kt.write_text(text)

    print("Reductions applied.")


def build():
    apply_reductions()
    log_path = ROOT / "build-output.txt"
    with open(log_path, "w") as logf:
        proc = subprocess.Popen(
            "./gradlew :app:assembleRelease --no-daemon --stacktrace",
            shell=True, cwd=ROOT, stdout=logf, stderr=subprocess.STDOUT,
        )
        try:
            proc.wait(timeout=3500)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            print("BUILD TIMED OUT after 3500s")
            sys.exit(1)

    full_output = log_path.read_text()
    print("=== ERROR LINES ===")
    for line in full_output.splitlines():
        low = line.lower()
        if "error" in low or "unresolved" in low or "cannot" in low or line.startswith("e: ") or "e: file" in low or "expecting" in low or "expected" in low:
            print(line)
    print("=== BUILD EXIT CODE:", proc.returncode, "===")
    print("=== LAST 20 LINES ===")
    print("\n".join(full_output.splitlines()[-20:]))

    apks = list((ROOT / "app/build/outputs/apk/release").glob("*.apk"))
    if apks:
        apk = apks[0]
        size = apk.stat().st_size
        print(f"APK: {apk} ({size} bytes, {size/1048576:.2f} MiB)")
    else:
        print("NO APK FOUND")
        sys.exit(1)


if MODE == "build":
    build()
else:
    recon()
    REPORT.write_text("\n".join(rep) + "\n")
    print("REPORT WRITTEN", REPORT)
