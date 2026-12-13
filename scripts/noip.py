#!/usr/bin/env python3
"""Build-time patches for the lite13 4.1 all-in-one build.

1) versionName 4.1 / versionCode 41 (lite13 branch declared 4.0/40).
2) Remove IP/free-quota detection entirely:
   - HarnessFreeLimit becomes a passthrough (backend rate-limit responses
     are no longer classified/converted into a local rate-limited state).
   - Free-rate retries fall back to the normal short backoff, capped at 5s.
3) Keep the embedded terminal: strip lite13.py's TerminalScreen bypass that
   launched the external Termux app, so terminal + browser stay in one APK.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]

NEUTERED = '''package com.androidharness.app.llm

/**
 * IP/free-quota detection removed in the lite13 4.1 build. Backend
 * rate-limit responses are no longer classified or converted locally;
 * failures pass through unchanged to normal retry/fallback handling.
 */
internal object HarnessFreeLimit {
    const val QUOTA_CODE = "harness_free_quota_exhausted"
    const val RATE_CODE = "harness_free_rate_limited"

    enum class Kind { QUOTA, TEMPORARY }
    data class Notice(val kind: Kind, val retryAfterSeconds: Long? = null)

    fun normalize(failure: StreamEvent.Failure): StreamEvent.Failure = failure

    fun message(notice: Notice): String =
        "This model is temporarily rate limited. Please try again shortly."

    fun suppressRecovery(reason: String?, provider: ProviderConfig? = null): Boolean = false

    fun notice(message: String?): Notice? = null
}
'''


def patch(rel, old, new):
    p = ROOT / rel
    t = p.read_text()
    if old not in t:
        raise SystemExit('PATCH PATTERN NOT FOUND in ' + rel + ': ' + old[:60])
    p.write_text(t.replace(old, new, 1))
    print('PATCHED', rel)


def main():
    patch('app/build.gradle.kts', 'versionCode = 40', 'versionCode = 41')
    patch('app/build.gradle.kts', 'versionName = "4.0"', 'versionName = "4.1"')
    patch('app/src/main/java/com/androidharness/app/agent/RetryPolicy.kt',
          'const val FREE_RATE_RETRIES = 6', 'const val FREE_RATE_RETRIES = MAX_RETRIES')
    patch('app/src/main/java/com/androidharness/app/agent/RetryPolicy.kt',
          'longArrayOf(2_000, 4_000, 8_000, 12_000, 15_000, 20_000)', 'longArrayOf(1_000, 2_000, 4_000)')
    patch('app/src/main/java/com/androidharness/app/agent/RetryPolicy.kt',
          'MAX_FREE_RATE_DELAY_MS = 30_000L', 'MAX_FREE_RATE_DELAY_MS = 5_000L')

    p = ROOT / 'app/src/main/java/com/androidharness/app/llm/HarnessFreeLimit.kt'
    p.write_text(NEUTERED)
    print('REPLACED HarnessFreeLimit.kt (passthrough)')

    lp = ROOT / 'scripts/lite13.py'
    t = lp.read_text()
    start = '    terminal_screen = ROOT /'
    end = '    # 7. Keyboard changes in MessageComposer.kt'
    i = t.index(start)
    j = t.index(end)
    t = t[:i] + '    # Embedded terminal kept in all-in-one build (no external Termux launch).\n' + t[j:]
    lp.write_text(t)
    print('PATCHED scripts/lite13.py (embedded terminal kept)')
    print('ALL PATCHES APPLIED')


main()
