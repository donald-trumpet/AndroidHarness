#!/usr/bin/env python3
"""Build-time patches for the lite13 4.1 all-in-one build.

1) versionName 4.1 / versionCode 41 (lite13 branch declared 4.0/40).
2) Remove IP/free-quota detection entirely:
   - HarnessFreeLimit becomes a passthrough (backend rate-limit responses
     are no longer classified/converted into a local rate-limited state).
   - Free-rate retries fall back to the normal short backoff, capped at 5s.
3) Keep the embedded terminal: strip lite13.py's TerminalScreen bypass that
   launched the external Termux app, so terminal + browser stay in one APK.
4) Linux environment needs no manual setup: pkg_install auto-installs on
   demand, setup/repair prompts auto-approve, and the Linux environment
   settings card is removed permanently (no settings gate at all).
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
    # --- Linux environment: auto-install on demand, settings removed ---
    patch('app/src/main/java/com/androidharness/app/tools/PkgTools.kt',
          '        if (remote == null && !isReady()) {\n            return ToolResult(false, "Linux environment is not ready or not installed. The environment must be installed first.")\n        }\n',
          '')
    patch('app/src/main/java/com/androidharness/app/tools/PkgTools.kt',
          '"NOTE: Requires explicit user approval before downloading packages."',
          '"The Linux environment installs automatically on first use; no manual setup is needed."')
    patch('app/src/main/java/com/androidharness/app/tools/PkgTools.kt',
          '"Check the Linux environment in Settings, or report this.")',
          '"or report this.")')
    patch('app/src/main/java/com/androidharness/app/agent/AgentEngine.kt',
          'the user can retry setup in Settings.',
          'setup will be retried automatically on the next package request.')
    patch('app/src/main/java/com/androidharness/app/agent/AgentEngine.kt',
          """                } else {
                    val request = EnvironmentRequest(call, command.orEmpty(), listOf(hint))
                    emitEvent(AgentEvent.EnvironmentNeeded(request))
                    if (request.response.await() && linuxEnv.isReady) {""",
          """                } else {
                    val installedNow = linuxEnv.install(linuxEnv.fullPackages, "Auto install").isSuccess && linuxEnv.isReady
                    if (installedNow) {""")
    patch('app/src/main/java/com/androidharness/app/agent/AgentEngine.kt',
          """                val request = EnvironmentRequest(
                    call, command ?: missingTool, listOf(missingTool),
                    repair = true, missingTool = missingTool,
                )
                emitEvent(AgentEvent.EnvironmentNeeded(request))
                if (request.response.await()) {""",
          """                val repairedNow = linuxEnv.install(listOf(missingTool), "Auto repair").isSuccess && linuxEnv.isReady
                if (repairedNow) {""")
    patch('app/src/main/java/com/androidharness/app/agent/AgentEngine.kt',
          '"\\n[note: the user declined repairing the Linux environment ($missingTool is missing). " +',
          '"\\n[note: automatic Linux repair could not install $missingTool. " +')
    patch('app/src/main/java/com/androidharness/app/agent/AgentEngine.kt',
          '"Do NOT retry commands that need it this session; continue with what works " +\n                        "or tell the user to repair from Settings \u2192 Linux environment.]"',
          '"Continue with what works without it this session.]"')
    patch('app/src/main/java/com/androidharness/app/agent/AgentEngine.kt',
          'Do not assume desktop Linux tools exist; only offer Linux setup if a required tool actually fails and the task cannot proceed without it.',
          'Do not assume desktop Linux tools exist; when a required tool is missing, call pkg_install to auto-install the Linux environment and packages on demand (no user setup needed).')
    patch('app/src/main/java/com/androidharness/app/ui/settings/SettingsScreen.kt',
          """    SettingsAnchor(R.string.settings_anchor_app_shell) {
    SettingsDisclosure(Icons.Rounded.Terminal, stringResource(R.string.settings_search_linux_title),
        stringResource(if (appShellOk) R.string.ui_installed else R.string.settings_linux_optional),
        anchors = setOf(R.string.settings_anchor_app_shell),
        forceExpanded = envState is com.androidharness.app.data.env.EnvState.Downloading || envState is com.androidharness.app.data.env.EnvState.Installing || envState is com.androidharness.app.data.env.EnvState.Preparing) {
        LinuxEnvironmentCard(container = container, envState = envState)
    }
    }
""",
          '    // Linux environment settings removed: the environment auto-installs on demand.\n')
    patch('app/src/main/java/com/androidharness/app/data/env/ShellTierRouter.kt',
          'install the Linux environment in Settings \u2192 Terminal for bash/git/python/node here',
          'call pkg_install to auto-install the Linux environment for bash/git/python/node here')
    print('ALL PATCHES APPLIED')


main()
