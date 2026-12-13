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
    # --- Terminal 159 fix: pick linker by supported ABIs, not mere existence ---
    patch('app/src/main/java/com/androidharness/app/data/env/LinuxEnvironment.kt',
          '        Build.VERSION.SDK_INT < Build.VERSION_CODES.Q -> null\n        File("/system/bin/linker64").exists() -> "/system/bin/linker64"\n',
          '        Build.VERSION.SDK_INT < Build.VERSION_CODES.Q -> null\n        Build.SUPPORTED_64_BIT_ABIS.isEmpty() && File("/system/bin/linker").exists() -> "/system/bin/linker"\n        File("/system/bin/linker64").exists() -> "/system/bin/linker64"\n')
    patch('app/src/main/java/com/androidharness/app/terminal/InteractiveTerminalManager.kt',
          '        val dir = cwd.takeIf { it.isDirectory } ?: linuxEnv.shellFallbackRoot',
          '        val dir = (cwd.takeIf { it.isDirectory } ?: linuxEnv.shellFallbackRoot).apply { mkdirs() }')
    # --- Unlimited live local servers: probe many more dev ports ---
    patch('app/src/main/java/com/androidharness/app/core/LocalPortProbe.kt',
          '    val COMMON_PORTS = listOf(3000, 5173, 8000, 8080, 4321, 8081, 5000, 8888, 4200, 9000)',
          '    val COMMON_PORTS = listOf(80, 443, 1234, 1313, 2020, 3000, 3001, 3002, 3333, 4000, 4173, 4200, 4321, 4444, 5000, 5173, 5174, 5500, 5555, 6006, 7000, 7070, 7777, 8000, 8001, 8002, 8080, 8081, 8082, 8083, 8443, 8787, 8888, 9000, 9001, 9090, 9999, 10000)')
    # --- Parallel subagents: raise cap 2 -> 16 ---
    patch('app/src/main/java/com/androidharness/app/agent/SubagentRuns.kt',
          '    parallelism: Int = 2,',
          '    parallelism: Int = 16,')
    # --- Setting: ask multiple-choice until main task complete ---
    patch('app/src/main/java/com/androidharness/app/data/SettingsRepository.kt',
          '    val autoContinueQuestions: Boolean = true,\n',
          '    val autoContinueQuestions: Boolean = true,\n    /** Agent must ask a multiple-choice question before ending a turn while the main task is incomplete. */\n    val askMultipleChoiceUntilComplete: Boolean = false,\n')
    patch('app/src/main/java/com/androidharness/app/data/SettingsRepository.kt',
          '        val AUTO_CONTINUE_QUESTIONS = booleanPreferencesKey("auto_continue_questions")\n',
          '        val AUTO_CONTINUE_QUESTIONS = booleanPreferencesKey("auto_continue_questions")\n        val ASK_MC_UNTIL_COMPLETE = booleanPreferencesKey("ask_mc_until_complete")\n')
    patch('app/src/main/java/com/androidharness/app/data/SettingsRepository.kt',
          '            autoContinueQuestions = prefs[Keys.AUTO_CONTINUE_QUESTIONS] ?: true,\n',
          '            autoContinueQuestions = prefs[Keys.AUTO_CONTINUE_QUESTIONS] ?: true,\n            askMultipleChoiceUntilComplete = prefs[Keys.ASK_MC_UNTIL_COMPLETE] ?: false,\n')
    patch('app/src/main/java/com/androidharness/app/data/SettingsRepository.kt',
          '            p[Keys.AUTO_CONTINUE_QUESTIONS] = s.autoContinueQuestions\n',
          '            p[Keys.AUTO_CONTINUE_QUESTIONS] = s.autoContinueQuestions\n            p[Keys.ASK_MC_UNTIL_COMPLETE] = s.askMultipleChoiceUntilComplete\n')
    patch('app/src/main/java/com/androidharness/app/data/SettingsRepository.kt',
          """    suspend fun setAutoContinueQuestions(enabled: Boolean) {
        context.settingsStore.edit { it[Keys.AUTO_CONTINUE_QUESTIONS] = enabled }
    }
""",
          """    suspend fun setAutoContinueQuestions(enabled: Boolean) {
        context.settingsStore.edit { it[Keys.AUTO_CONTINUE_QUESTIONS] = enabled }
    }

    suspend fun setAskMultipleChoiceUntilComplete(enabled: Boolean) {
        context.settingsStore.edit { it[Keys.ASK_MC_UNTIL_COMPLETE] = enabled }
    }
""")
    patch('app/src/main/res/values/agent_controls_strings.xml',
          '    <string name="auto_continue_desc">When enabled, agent questions automatically continue with the recommended option after 5 minutes without an answer. When disabled, current and future questions wait for your response.</string>\n',
          '    <string name="auto_continue_desc">When enabled, agent questions automatically continue with the recommended option after 5 minutes without an answer. When disabled, current and future questions wait for your response.</string>\n    <string name="ask_mc_title">Ask multiple-choice until done</string>\n    <string name="ask_mc_desc">The agent asks you a multiple-choice question about the next step before ending its turn, and keeps asking until the main task is complete.</string>\n')
    patch('app/src/main/java/com/androidharness/app/ui/settings/AgentBehaviorSection.kt',
          '    onAutoContinueQuestions: (Boolean) -> Unit = {},\n',
          '    onAutoContinueQuestions: (Boolean) -> Unit = {},\n    onAskMultipleChoiceUntilComplete: (Boolean) -> Unit = {},\n')
    patch('app/src/main/java/com/androidharness/app/ui/settings/AgentBehaviorSection.kt',
          """                    Switch(checked = settings.autoContinueQuestions, onCheckedChange = null)
                }
            }
        }
        BehaviorGroup(stringResource(R.string.as_group), Icons.Rounded.Tune) {""",
          """                    Switch(checked = settings.autoContinueQuestions, onCheckedChange = null)
                }
            }
            SettingsAnchor(R.string.ask_mc_title) {
                Row(
                    Modifier.fillMaxWidth().clickable(role = Role.Switch) { onAskMultipleChoiceUntilComplete(!settings.askMultipleChoiceUntilComplete) }.padding(16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(stringResource(R.string.ask_mc_title), style = MaterialTheme.typography.titleSmall)
                        Text(stringResource(R.string.ask_mc_desc), style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Switch(checked = settings.askMultipleChoiceUntilComplete, onCheckedChange = null)
                }
            }
        }
        BehaviorGroup(stringResource(R.string.as_group), Icons.Rounded.Tune) {""")
    patch('app/src/main/java/com/androidharness/app/ui/settings/SettingsScreen.kt',
          '        onAutoContinueQuestions = { scope.launch { container.settings.setAutoContinueQuestions(it) } },\n',
          '        onAutoContinueQuestions = { scope.launch { container.settings.setAutoContinueQuestions(it) } },\n        onAskMultipleChoiceUntilComplete = { scope.launch { container.settings.setAskMultipleChoiceUntilComplete(it) } },\n')
    patch('app/src/main/java/com/androidharness/app/ui/settings/AgentSettingsCatalog.kt',
          '            sensitive = true, read = { it.autoContinueQuestions.toString() }, write = { r, v -> r.setAutoContinueQuestions(bool(v)) }),\n',
          """            sensitive = true, read = { it.autoContinueQuestions.toString() }, write = { r, v -> r.setAutoContinueQuestions(bool(v)) }),
        AgentSetting("ask_mc_until_complete", R.string.ask_mc_title, SettingsPage.AGENT, SettingKind.Toggle,
            "When on, the agent asks a multiple-choice question before ending a turn while the main task is incomplete, and keeps asking until it is complete.",
            R.string.ask_mc_title, "multiple choice ask question until complete task nonstop next step",
            sensitive = true, read = { it.askMultipleChoiceUntilComplete.toString() }, write = { r, v -> r.setAskMultipleChoiceUntilComplete(bool(v)) }),
""")
    patch('app/src/main/java/com/androidharness/app/agent/AgentEngine.kt',
          '${if (appSettings.autoContinueQuestions) " If nobody answers within 5 minutes the app continues with that option for the user, so never recommend one that deletes data, spends money or cannot be undone." else ""}',
          '${if (appSettings.autoContinueQuestions) " If nobody answers within 5 minutes the app continues with that option for the user, so never recommend one that deletes data, spends money or cannot be undone." else ""}${if (appSettings.askMultipleChoiceUntilComplete) " ALWAYS ASK MULTIPLE-CHOICE UNTIL DONE: before ending your turn, if the main task is not fully complete, you MUST call ask_user with 2-4 concrete options for the next step (recommended first) and wait for the answer. Keep asking turn after turn and never stop while the main task is unfinished; only finish without asking when the main task is completely done." else ""}')
    print('ALL PATCHES APPLIED')


main()
