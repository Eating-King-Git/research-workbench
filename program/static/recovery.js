'use strict';
/* Monitor read-side versions only. Never replay writes or discard an editor. */
window.watchWorkbenchIndex = function ({version, editing, retry}) {
  if (location.protocol === 'file:') return {failed(){}, ready(){}};
  const banner = document.createElement('aside');
  banner.id = 'index-recovery';
  banner.setAttribute('role', 'status');
  banner.style.cssText = 'position:fixed;bottom:12px;left:12px;max-width:min(90vw,34rem);padding:12px;background:#fff;border:1px solid #538479;color:#183d38;z-index:10000;border-radius:8px';
  const message = document.createElement('span');
  const button = document.createElement('button');
  button.type = 'button';
  banner.append(message, button);
  banner.hidden = true;
  document.body.append(banner);
  let timer, busy = false, failed = false, delay = 3000;
  function show(zh, en) {
    const english = document.documentElement.lang === 'en';
    message.textContent = (english ? en : zh) + ' ';
    button.textContent = english ? 'Retry' : '重新检查';
    banner.hidden = false;
  }
  function schedule(ms) {
    clearTimeout(timer);
    if (!document.hidden) timer = setTimeout(check, ms);
  }
  function waiting() {
    show('暂时无法读取最新资料，正在自动重试。', 'Cannot read the latest index. Retrying automatically.');
    schedule(delay);
    delay = Math.min(30000, delay * 2);
  }
  function ready() {
    failed = false;
    banner.hidden = true;
    delay = 3000;
    schedule(20000);
  }
  async function check() {
    if (busy || document.hidden) return;
    busy = true;
    try {
      const r = await fetch('/api/index-status', {cache:'no-store', signal:AbortSignal.timeout(12000)});
      if (!r.ok) throw Error();
      const status = await r.json();
      if (!status.index_id) throw Error();
      if (!failed && (!version() || status.index_id === version())) return ready();
      if (document.hidden || editing() || window.researchNotesBusy?.() ||
          document.querySelector('dialog[open]') || window.getSelection()?.toString() ||
          document.activeElement?.matches('input,textarea,select,[contenteditable=true]')) {
        show('已保留当前页面。请先保存草稿、关闭编辑窗口或取消选文。',
             'Page preserved. Save drafts, close the editor or clear the selection first.');
        schedule(4000);
        return;
      }
      if (failed) await retry();
      else location.reload(); // Keep the original hash, section and annotation ID.
    } catch {
      waiting();
    } finally {
      busy = false;
    }
  }
  const wake = () => schedule(100);
  for (const event of ['focus','pageshow','online']) window.addEventListener(event, wake);
  document.addEventListener('visibilitychange', wake);
  button.onclick = check;
  schedule(20000);
  return {failed(){failed = true; waiting();}, ready};
};
