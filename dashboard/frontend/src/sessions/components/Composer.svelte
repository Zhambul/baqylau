<script lang="ts">
  import { onDestroy, onMount, untrack } from 'svelte';

  import { sendText } from '../../api/controls';
  import {
    saveComposerDraft,
    saveComposerDraftOnExit,
  } from '../../api/session-preferences';
  import { getAppState } from '../../app/app-context';
  import type { RequestId } from '../../app/domain-ids';
  import AttachmentButton from '../../attachments/AttachmentButton.svelte';
  import AttachmentStrip from '../../attachments/AttachmentStrip.svelte';
  import {
    filesFromClipboard,
    hasDraggedFiles,
  } from '../../attachments/attachment-tray.svelte';
  import SlashCommandMenu from '../../commands/SlashCommandMenu.svelte';
  import type { ControlOutcome } from '../../controls/model';
  import DictationButton from '../../dictation/DictationButton.svelte';
  import type { Entry } from '../../entries/model';
  import type { LaunchDisplay, LaunchInput } from '../../new-session/model';
  import { autoGrow } from '../../shared/browser/auto-grow';
  import { isIPad } from '../../shared/browser/device';
  import { newRequestId } from '../../shared/browser/identity';
  import { reportClientFailure } from '../../shared/browser/optimistic-action';
  import type { SessionViewState } from '../session-view-state.svelte';

  const DRAFT_DELAY_MS = 350;
  let { view }: { view: SessionViewState } = $props();

  const appState = getAppState();
  const ipad = isIPad();
  let textarea = $state<HTMLTextAreaElement>();
  let composer = $state<HTMLElement>();
  let slashMenu = $state<{ handleKey: (event: KeyboardEvent) => boolean }>();
  let dictation = $state<{ stop: () => void }>();
  let draft = $state('');
  let seeded = $state(false);
  let edited = false;
  let focused = $state(false);
  let focusedSequence = -1;
  let pendingSave: { text: string; sequence: number } | null = null;
  let saveFailed = $state(false);
  let remoteSequence = -1;
  let pendingRemote = $state<{ text: string; sequence: number } | null>(null);
  let sending = $state(false);
  let failure = $state<string | null>(null);
  // The notice of a send that the session did not confirm. It shows only
  // while the feed has that prompt as pending: a delivered prompt clears it.
  let unconfirmedSend = $state<{
    readonly requestId: RequestId;
    readonly notice: string;
  } | null>(null);
  let dropping = $state(false);
  let historyIndex = $state<number | null>(null);
  let historyBase = $state('');
  let mounted = true;
  let timer: ReturnType<typeof setTimeout> | null = null;

  window.addEventListener('pagehide', persistDraft);

  const connected = $derived(appState.connection === 'connected');
  const canSend = $derived(
    view.live === true && view.capabilities?.send === true,
  );
  const canResume = $derived(
    view.live === false &&
      (view.session?.workingDirectory.trim().length ?? 0) > 0,
  );
  const editable = $derived(canSend || canResume);
  const usable = $derived(connected && editable);
  const draftNotice = $derived(
    !connected && editable
      ? 'Reconnecting. You can continue to type.'
      : saveFailed
        ? 'The dashboard could not save the draft.'
        : null,
  );
  const suggestion = $derived(
    view.application?.terminal.inputState?.suggestion ?? '',
  );
  const placeholder = $derived(
    suggestion.length > 0 && draft.length === 0
      ? suggestion
      : canSend
        ? 'message this session…'
        : canResume
          ? 'resume this session…'
          : view.capabilities?.send === false
            ? "this session's tool can't be messaged from here"
            : 'session is not live',
  );
  const promptHistory = $derived(
    view.entries
      .filter(isDeliveredPrompt)
      .map((entry) => entry.body.content.text),
  );
  const unconfirmedNotice = $derived(
    unconfirmedSend !== null &&
      view.pendingPrompts.some(
        (prompt) => prompt.requestId === unconfirmedSend?.requestId,
      )
      ? unconfirmedSend.notice
      : null,
  );
  const shownFailure = $derived(
    view.attachmentTray.failure ?? failure ?? unconfirmedNotice,
  );

  $effect(() => {
    const application = view.application;
    if (application === null) return;
    const saved = application.composer.draft;
    untrack(() => {
      if (!seeded) {
        // A snapshot taken before Send can still contain the previous draft.
        if (!sending && !edited && pendingSave === null && saved !== null) {
          draft = saved.text;
          remoteSequence = saved.sequence;
        }
        seeded = true;
        return;
      }
      if (saved === null) {
        if (!focused && !edited && pendingSave === null) draft = '';
        return;
      }
      if (
        (saved.origin === view.clientId &&
          saved.sequence <= view.localDraftSequence) ||
        saved.sequence <= remoteSequence
      )
        return;
      if (sending || edited || pendingSave !== null) {
        pendingRemote = { text: saved.text, sequence: saved.sequence };
        return;
      }
      draft = saved.text;
      edited = false;
      remoteSequence = saved.sequence;
    });
  });

  $effect(() => {
    // A live session can load its send capability after the input appears.
    const sequence = view.composerFocusSequence;
    if (sequence === focusedSequence || !editable || sending || !textarea)
      return;
    focusedSequence = sequence;
    if (
      sequence === 0 &&
      document.activeElement?.matches('input, textarea, [contenteditable]')
    )
      return;
    textarea.focus({ preventScroll: true });
  });

  $effect(() => {
    // A resume keeps the session id, so this composer can stay open. The
    // view that becomes live ends the resume.
    if (view.live === true) sending = false;
  });

  $effect(() => {
    const override = view.composerOverride;
    if (override === null) return;
    edited = true;
    draft = override.text;
    view.consumeComposerOverride(override.sequence);
    requestAnimationFrame(() => {
      textarea?.focus();
    });
  });

  $effect(() => {
    // A save can fail before the event stream reports the disconnect.
    if (connected && pendingSave !== null) {
      saveFailed = false;
      untrack(flushDraft);
    }
  });

  onMount(() => {
    if (!view.launchDraft) return;
    draft = view.launchDraft;
    view.launchDraft = '';
    input(draft);
  });

  onDestroy(() => {
    mounted = false;
    window.removeEventListener('pagehide', persistDraft);
    if (timer !== null || saveFailed) flushDraft();
  });

  function queueDraft(text: string): void {
    if (timer !== null) clearTimeout(timer);
    timer = null;
    view.localDraftSequence = Math.max(view.localDraftSequence + 1, Date.now());
    pendingSave = { text, sequence: view.localDraftSequence };
  }

  function dispatchDraft(text: string): void {
    queueDraft(text);
    flushDraft();
  }

  function flushDraft(): void {
    if (timer !== null) clearTimeout(timer);
    timer = null;
    if (pendingSave === null || !connected) return;
    // Keep the edit time on retry. A late response must not change a newer edit.
    const attempt = { ...pendingSave };
    pendingSave = attempt;
    void saveComposerDraft(
      view.sessionId,
      attempt.text,
      view.clientId,
      attempt.sequence,
    )
      .then((saved) => {
        if (pendingSave !== attempt) return;
        pendingSave = null;
        saveFailed = !saved;
      })
      .catch(() => {
        if (pendingSave === attempt) saveFailed = true;
      });
  }

  function persistDraft(): void {
    if (pendingSave === null) return;
    if (timer !== null) clearTimeout(timer);
    timer = null;
    const { text, sequence } = pendingSave;
    if (!saveComposerDraftOnExit(view.sessionId, text, view.clientId, sequence))
      flushDraft();
  }

  function input(text: string): void {
    edited = true;
    failure = null;
    unconfirmedSend = null;
    historyIndex = null;
    queueDraft(text);
    timer = setTimeout(flushDraft, DRAFT_DELAY_MS);
  }

  function focus(): void {
    focused = true;
  }

  function blur(event: FocusEvent): void {
    focused = false;
    const next = event.relatedTarget;
    if (next instanceof Node && composer?.contains(next)) return;
    edited = false;
    const pending = pendingRemote;
    pendingRemote = null;
    if (pending === null || pending.sequence <= view.localDraftSequence) return;
    draft = pending.text;
    remoteSequence = pending.sequence;
  }

  function rejection(outcome: ControlOutcome): string | null {
    if (outcome.kind === 'message-delivery') return null;
    if (outcome.status !== 'rejected') return null;
    if (outcome.reason !== null && outcome.reason.length > 0)
      return outcome.reason;
    return 'the session rejected the message';
  }

  function unconfirmed(outcome: ControlOutcome): string | null {
    if (outcome.kind === 'message-delivery') return null;
    if (outcome.status !== 'indeterminate') return null;
    const notice =
      'the session did not confirm the message — check the terminal before you send it again';
    return outcome.reason !== null && outcome.reason.length > 0
      ? `${notice} (${outcome.reason})`
      : notice;
  }

  function restoreFailedSend(
    text: string,
    sequence: number,
    reason: string,
  ): void {
    if (view.localDraftSequence !== sequence || draft.length > 0) {
      // Keep the new draft. The user can copy the failed message from the alert.
      failure = text ? `${reason} — “${text}”` : reason;
      return;
    }
    failure = reason;
    draft = text;
    dispatchDraft(text);
  }

  async function submit(): Promise<void> {
    dictation?.stop();
    const text = draft.trim();
    const attachments = view.attachmentTray.attachments;
    if (
      sending ||
      !usable ||
      (text.trim().length === 0 && attachments.length === 0)
    )
      return;
    if (view.attachmentTray.pending) {
      failure = 'attachment still uploading; one moment…';
      return;
    }
    sending = true;
    failure = null;
    unconfirmedSend = null;
    if (canResume) {
      await resume(text, attachments);
      return;
    }
    const requestId = newRequestId();
    view.showPendingPrompt(requestId, text);
    const sentFiles = view.attachmentTray.items;
    edited = false;
    pendingRemote = null;
    historyIndex = null;
    draft = '';
    // This immediate clear has a later dispatch timestamp than every pending save.
    dispatchDraft('');
    const sequence = view.localDraftSequence;
    if (!ipad) textarea?.focus({ preventScroll: true });
    try {
      const outcome = await sendText(
        view.sessionId,
        requestId,
        text,
        attachments,
        false,
      );
      const rejected = rejection(outcome);
      if (rejected !== null) {
        view.settlePendingPrompt(requestId, 'dropped', outcome.status);
        restoreFailedSend(text, sequence, rejected);
        return;
      }
      // The harness can have the text already. The prompt stays in the feed,
      // where the delivered message settles it, and the composer does not
      // give the text back for a second send.
      const notice = unconfirmed(outcome);
      unconfirmedSend = notice === null ? null : { requestId, notice };
      if (outcome.kind === 'message-delivery' && outcome.status === 'queued') {
        view.settlePendingPrompt(requestId, 'dropped', 'queued');
        view.queuePendingPrompt(requestId, text);
      } else if (
        outcome.kind === 'message-delivery' &&
        outcome.status === 'sent'
      ) {
        view.confirmPendingPrompt(requestId);
      }
      for (const file of sentFiles) view.attachmentTray.remove(file.id);
    } catch (error) {
      view.settlePendingPrompt(requestId, 'dropped', 'send-failed');
      reportClientFailure(view.sessionId, 'send', error, text.length);
      restoreFailedSend(
        text,
        sequence,
        error instanceof Error ? error.message : String(error),
      );
    } finally {
      sending = false;
    }
  }

  async function resume(
    text: string,
    attachments: LaunchInput['attachments'],
  ): Promise<void> {
    dispatchDraft('');
    const session = view.session;
    if (session === null) {
      sending = false;
      failure = 'session facts are unavailable';
      dispatchDraft(text);
      return;
    }
    const model = view.catalog?.models.find(
      (option) =>
        option.modelId === view.scopedActor?.model ||
        option.displayName === view.scopedActor?.model,
    );
    const input: LaunchInput = {
      harness: session.harness,
      workingDirectory: session.workingDirectory,
      initialText: text.length > 0 ? text : null,
      modelId: model?.modelId ?? null,
      effort: view.scopedActor?.effort ?? null,
      accountId: session.account?.accountId ?? null,
      resumeSessionId: session.sessionId,
      attachments,
    };
    const display: LaunchDisplay = {
      mode: 'resume',
      toolLabel: view.harness?.displayName ?? session.harness,
      model: model?.displayName ?? view.scopedActor?.model ?? '',
      effort: input.effort ?? '',
      account: session.account?.displayName ?? '',
      prompt: text,
    };
    try {
      await appState.beginComposerResume(input, display, () => {
        if (!mounted) return;
        sending = false;
        failure =
          'the session never came back — your message is kept; try again';
        dispatchDraft(text);
        appState.showToast('ask', 'resume timed out', failure);
      });
      edited = false;
      pendingRemote = null;
      draft = '';
      view.attachmentTray.clear();
      appState.showToast(
        'done',
        'resuming session',
        'your message starts the revived turn',
      );
    } catch (error) {
      sending = false;
      failure = error instanceof Error ? error.message : String(error);
      reportClientFailure(view.sessionId, 'resume', error, text.length);
      dispatchDraft(text);
      appState.showToast('ask', 'resume failed', failure);
      if (!ipad) textarea?.focus();
    }
  }

  function paste(event: ClipboardEvent): void {
    if (!usable || textarea === undefined) return;
    const files = filesFromClipboard(event);
    if (files.length === 0) return;
    event.preventDefault();
    void view.attachmentTray.pasteFiles(
      files,
      view.sessionId,
      view.uploadLimit,
      textarea,
    );
  }

  function dragover(event: DragEvent): void {
    if (!usable || !hasDraggedFiles(event)) return;
    event.preventDefault();
    dropping = true;
  }

  function drop(event: DragEvent): void {
    dropping = false;
    if (!usable || event.dataTransfer === null) return;
    const files = event.dataTransfer.files;
    if (files.length === 0) return;
    event.preventDefault();
    void view.attachmentTray.addFiles(files, view.sessionId, view.uploadLimit);
  }

  function pickFiles(files: FileList): void {
    void view.attachmentTray.addFiles(files, view.sessionId, view.uploadLimit);
  }

  function dictationFailure(message: string): void {
    failure = message;
  }

  function dictationTelemetry(
    name: string,
    details: Readonly<Record<string, string | number | boolean | null>>,
  ): void {
    view.recordBrowserEvent(name, details);
  }

  function keydown(event: KeyboardEvent): void {
    if (
      event.ctrlKey &&
      event.code === 'KeyQ' &&
      !event.shiftKey &&
      !event.altKey &&
      !event.metaKey
    ) {
      event.preventDefault();
      if (
        !event.repeat &&
        !event.isComposing &&
        !sending &&
        seeded &&
        draft.length === 0 &&
        view.attachmentTray.items.length === 0
      )
        view.closeFromKeyboard?.();
      return;
    }
    if (slashMenu?.handleKey(event) === true) return;
    if (
      (event.key === 'ArrowRight' || event.key === 'Tab') &&
      !event.ctrlKey &&
      !event.shiftKey &&
      !event.altKey &&
      !event.metaKey &&
      draft.length === 0 &&
      suggestion.length > 0
    ) {
      event.preventDefault();
      acceptSuggestion();
      return;
    }
    if (
      (event.key === 'ArrowUp' || event.key === 'ArrowDown') &&
      recallHistory(event.key === 'ArrowUp')
    ) {
      event.preventDefault();
      return;
    }
    if (
      !ipad &&
      event.key === 'Enter' &&
      !event.shiftKey &&
      !event.isComposing &&
      !event.altKey &&
      !event.ctrlKey &&
      !event.metaKey
    ) {
      event.preventDefault();
      void submit();
    }
  }

  function acceptSuggestion(): void {
    if (draft.length > 0 || suggestion.length === 0) return;
    draft = suggestion;
    input(draft);
    requestAnimationFrame(() => {
      textarea?.setSelectionRange(draft.length, draft.length);
    });
  }

  function recallHistory(up: boolean): boolean {
    if (textarea === undefined) return false;
    const inputElement = textarea;
    const navigating = historyIndex !== null;
    if (!navigating) {
      if (!up) return false;
      if (textarea.selectionStart !== 0 || textarea.selectionEnd !== 0)
        return false;
    }
    if (promptHistory.length === 0) return navigating;
    let next = historyIndex;
    if (next === null) {
      historyBase = draft;
      next = -1;
    }
    next += up ? 1 : -1;
    if (next >= promptHistory.length) next = promptHistory.length - 1;
    let auditIndex: number | 'draft';
    if (next < 0) {
      historyIndex = null;
      draft = historyBase;
      auditIndex = 'draft';
    } else {
      historyIndex = next;
      draft = promptHistory[next] ?? '';
      auditIndex = next;
    }
    requestAnimationFrame(() => {
      inputElement.setSelectionRange(draft.length, draft.length);
    });
    view.recordBrowserEvent('composer.recall', {
      dir: up ? 'up' : 'down',
      idx: auditIndex,
      n: promptHistory.length,
    });
    return true;
  }

  function isDeliveredPrompt(
    entry: Entry,
  ): entry is Extract<Entry, { readonly type: 'message' }> {
    return (
      entry.type === 'message' &&
      entry.body.role === 'user' &&
      entry.body.phase === 'prompt' &&
      entry.body.content.text.length > 0
    );
  }
</script>

<div
  bind:this={composer}
  class:dropping
  class="composer"
  role="group"
  aria-label="message composer"
  ondragover={dragover}
  ondragleave={(event) => {
    if (event.target === event.currentTarget) dropping = false;
  }}
  ondrop={drop}
>
  {#if view.harness?.supportsAttachments === true}
    <AttachmentStrip tray={view.attachmentTray} />
  {/if}
  <textarea
    bind:this={textarea}
    bind:value={draft}
    use:autoGrow={draft}
    class:hasghost={suggestion.length > 0 && draft.length === 0}
    aria-label="message"
    title={ipad || !usable
      ? undefined
      : 'Enter to send · Shift+Enter for a new line'}
    class="cinput"
    rows="1"
    spellcheck="false"
    disabled={!editable || (sending && canResume)}
    {placeholder}
    oninput={(event) => {
      input(event.currentTarget.value);
    }}
    onfocus={focus}
    onblur={blur}
    onpaste={paste}
    onkeydown={keydown}></textarea>
  {#if view.harness?.supportsAttachments === true}
    <AttachmentButton disabled={!usable || sending} onpick={pickFiles} />
  {/if}
  <DictationButton
    bind:this={dictation}
    {textarea}
    harness={view.session?.harness ?? ''}
    workingDirectory={view.session?.workingDirectory ?? ''}
    sessionId={view.sessionId}
    disabled={!usable || sending}
    onfailure={dictationFailure}
    ontelemetry={dictationTelemetry}
  />
  {#if ipad && suggestion.length > 0 && draft.length === 0}
    <button class="chint" type="button" onclick={acceptSuggestion}
      >use hint</button
    >
  {/if}
  <button
    class="csend"
    type="button"
    disabled={!usable ||
      sending ||
      (draft.trim().length === 0 &&
        view.attachmentTray.attachments.length === 0)}
    onclick={submit}
  >
    {sending
      ? canResume
        ? 'resuming…'
        : 'sending…'
      : canResume
        ? 'resume & send'
        : 'send'}
  </button>
  {#if shownFailure !== null}
    <div class="composer-error" role="alert">
      {shownFailure}
    </div>
  {:else if draftNotice !== null}
    <div class="composer-status" role="status">{draftNotice}</div>
  {/if}
  <SlashCommandMenu
    bind:this={slashMenu}
    bind:value={draft}
    commands={view.catalog?.commands ?? []}
    {textarea}
    host={composer}
    enterSends={!ipad}
    onneedcommands={() => {
      void view.retryCatalog();
    }}
  />
</div>

<style>
  .composer-status,
  .composer-error {
    flex-basis: 100%;
    font-size: 11px;
  }

  .composer-error {
    color: var(--red);
  }
</style>
