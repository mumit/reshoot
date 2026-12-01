// Added by `reshoot rec` to every page it opens: it watches what a person does (clicks, typing, Enter, scrolling)
// and reports each action with a selector that should still find the element in the next take.
(() => {
  if (window.__reshootRecording) return;
  window.__reshootRecording = true;
  // Pause lasts until Resume, even when restoring the app loads another page, which runs this script again.
  const remembered = () => { try { return sessionStorage.getItem('__reshootRecPaused') === '1'; } catch { return false; } };
  const remember = value => { try { sessionStorage.setItem('__reshootRecPaused', value ? '1' : ''); } catch {} };
  let delivery = Promise.resolve();
  let paused = remembered(), picking = null, toolbarHost = null, toolbarRoot = null;
  const own = ev => toolbarHost && ev.composedPath().includes(toolbarHost);
  const ignore = ev => own(ev) || paused || picking;
  const report = ev => { delivery = delivery.then(async () => window.__reshootRec(JSON.stringify(await ev))).catch(() => {}); };
  // Each action first closes what the last one changed, so that report comes before the new action.
  const send = ev => { if (ev.kind !== "changed") watch(ev); report(ev); };
  const css = s => (window.CSS && CSS.escape ? CSS.escape(s) : s.replace(/[^\w-]/g, "\\$&"));
  const unique = sel => { try { return document.querySelectorAll(sel).length === 1; } catch { return false; } };
  // ids and classes made by a framework or a build change between versions: "css-1x2y3z", "r:12:", "ember123"
  const madeUp = s => /\d{3,}|^[a-z]+-[a-z0-9]{5,}$|^:r|^r:|[A-Z0-9]{6,}/.test(s);

  // The most stable way to find e again: a test id, an id, a name, a label, its text, then its place in the page.
  // Returns [kind, value]: "css" for a selector, "text" for a [tag, text] pair found by its words.
  function locate(e) {
    for (const attr of ["data-testid", "data-test", "data-cy", "data-qa"]) {
      const v = e.getAttribute(attr);
      if (v && unique(`[${attr}="${css(v)}"]`)) return ["css", `[${attr}="${css(v)}"]`];
    }
    if (e.id && !madeUp(e.id) && unique("#" + css(e.id))) return ["css", "#" + css(e.id)];
    const tag = e.tagName.toLowerCase();
    for (const attr of ["name", "aria-label", "placeholder", "title"]) {
      const v = e.getAttribute(attr);
      if (v && unique(`${tag}[${attr}="${css(v)}"]`)) return ["css", `${tag}[${attr}="${css(v)}"]`];
    }
    const text = (e.innerText || e.value || "").trim().replace(/\s+/g, " ");
    if (["a", "button", "summary", "label"].includes(tag) || e.getAttribute("role") === "button" || e.getAttribute("role") === "tab") {
      if (text && text.length <= 40) {
        const same = [...document.querySelectorAll(tag)].filter(x => (x.innerText || "").trim().replace(/\s+/g, " ") === text);
        if (same.length === 1) return ["text", [tag, text]];
      }
    }
    return ["css", path(e) || tag];
  }

  // A path from the nearest ancestor with a stable id (or the body), with :nth-of-type where it's needed. It always
  // goes up to that anchor: "li" may be the only list item now, but "#list > li" still means the same one later.
  function path(e) {
    const parts = [];
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) {
      if (n === document.body) { parts.unshift("body"); break; }
      if (n.id && !madeUp(n.id) && unique("#" + css(n.id))) { parts.unshift("#" + css(n.id)); break; }
      let part = n.tagName.toLowerCase();
      const sibs = n.parentElement ? [...n.parentElement.children].filter(x => x.tagName === n.tagName) : [];
      if (sibs.length > 1) part += `:nth-of-type(${sibs.indexOf(n) + 1})`;
      parts.unshift(part);
    }
    return parts.join(" > ");
  }

  // What each action changed on the page, so the draft can suggest result checks: text that appeared, a list that
  // got shorter, a label that changed, a new address. The page is compared just before the action and once it has
  // settled, a second later or when the next action starts. Typing in one field is one action until something else is
  // done, so a search is compared before its first letter and after its last.
  const INLINE = new Set(["span", "small", "b", "i", "em", "strong", "a", "code", "mark", "time", "abbr", "sub", "sup",
                          "br", "img", "svg", "label"]);
  const shown = e => e.isConnected && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden";
  const words = e => (e.innerText || "").trim().replace(/\s+/g, " ");
  const spot = e => { const w = locate(e); return w[0] === "css" ? w[1] : path(e); };  // a selector, not a text match
  // Elements that hold words of their own: a list item, a heading, a status line. Not the field being typed in.
  function snapshot() {
    const items = [], lists = [];
    const all = document.body ? document.body.querySelectorAll("*") : [];
    if (all.length > 5000) return null;  // too big a page to compare quickly
    for (const e of all) {
      if (e === toolbarHost) continue;
      const tag = e.tagName.toLowerCase();
      if (["script", "style", "template", "input", "textarea", "select", "option"].includes(tag)) continue;
      const kids = [...e.children];
      if (kids.length > 1) {
        const first = kids[0].tagName;
        if (kids.every(k => k.tagName === first)) lists.push([e, first.toLowerCase(), kids.length]);
      }
      if (kids.every(k => INLINE.has(k.tagName.toLowerCase())) && shown(e)) {
        const text = words(e);
        if (text && text.length <= 120) items.push([e, text]);
      }
    }
    return { items, lists };
  }
  let watching = null, timer;
  function watch(ev) {
    if (watching && ev.kind === "type" && watching.kind === "type" && JSON.stringify(ev.where) === watching.where) {
      clearTimeout(timer); timer = setTimeout(flush, 1000);  // the same run of typing
      return;
    }
    flush();
    if (!["click", "type", "key", "select", "upload", "hover"].includes(ev.kind)) return;
    watching = { kind: ev.kind, where: JSON.stringify(ev.where), href: location.href, before: snapshot() };
    timer = setTimeout(flush, 1000);
  }
  function flush() {
    clearTimeout(timer);
    const w = watching;
    watching = null;
    if (!w) return;
    const changes = [];
    if (location.href !== w.href) changes.push({ kind: "url", href: location.href });
    const after = w.before && snapshot();
    if (after) {
      const had = new Set(w.before.items.map(([, text]) => text));
      const old = new Map(w.before.items);
      for (const [e, text] of after.items) {
        if (old.has(e) && old.get(e) !== text) changes.push({ kind: "changed", where: spot(e), text });
        else if (!had.has(text)) {
          // The list it's in, when there is one: "#list" contains it, whichever place it takes.
          let row = e;
          while (row.parentElement && row.parentElement !== document.body &&
                 ![...row.parentElement.children].some(s => s !== row && s.tagName === row.tagName)) row = row.parentElement;
          const box = row.parentElement && row.parentElement !== document.body ? row.parentElement : e.parentElement;
          changes.push({ kind: "added", where: spot(box), text });
        }
      }
      // The same list, now shorter, as a search leaves it. Counted as a replay's count check counts them, hidden ones
      // too, and never down to none: a list a tab hid or a page emptied while loading isn't a result.
      for (const [e, tag, n] of w.before.lists) {
        const now = e.isConnected ? [...e.children].filter(k => k.tagName.toLowerCase() === tag).length : n;
        if (now < n && now > 0 && e.getClientRects().length) changes.push({ kind: "fewer", where: spot(e) + " > " + tag, count: now, was: n });
      }
    }
    if (changes.length) report({ kind: "changed", changes });
  }
  addEventListener("pagehide", flush);
  window.__reshootFlush = () => { flush(); return delivery; };  // for the end of a session that is driven, not closed by hand

  // Clicks on what's really clickable, not the span inside the button.
  const target = e => e.closest("a, button, input, textarea, select, label, summary, [role=button], [role=tab], [onclick], [contenteditable=true]") || e;
  const field = e => e && (e.matches("input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit]), textarea") || e.isContentEditable);

  // A click with no mouse behind it (detail 0) is the browser's own: Enter in a form "clicks" its submit button.
  // Recording it too would submit twice on replay, since the Enter is recorded already.
  // A click on the page's background (the body itself) does nothing, so it isn't recorded.
  addEventListener("click", ev => {
    if (ignore(ev)) return;
    if (!ev.isTrusted || ev.detail === 0) return;
    const e = target(ev.target);
    if (e === document.body || e === document.documentElement || !e.tagName || e.matches('input[type=file]') || e.control?.type === 'file') return;
    send({ kind: "click", where: locate(e), field: !!field(e), label: label(e), fallbacks: window.__reshootTargets(e) });
  }, true);
  // What a field held before the typing started, so replaying can tell adding text from clearing or changing it.
  const valueOf = e => (e.isContentEditable ? e.innerText : e.value) || "";
  const before = new WeakMap();
  addEventListener("focusin", ev => { if (!ignore(ev) && field(ev.target)) before.set(ev.target, valueOf(ev.target)); }, true);
  addEventListener("input", ev => {
    if (ignore(ev) || !ev.isTrusted || !field(ev.target) || ev.target.type === 'file') return;
    const e = ev.target;
    send({ kind: "type", where: locate(e), value: valueOf(e), before: before.get(e) ?? "", secret: e.type === "password", label: label(e), fallbacks: window.__reshootTargets(e) });
  }, true);
  addEventListener("keydown", ev => {
    if (ignore(ev) || !ev.isTrusted || !["Enter", "Escape", "Tab"].includes(ev.key)) return;
    send({ kind: "key", key: ev.key, where: locate(ev.target), fallbacks: window.__reshootTargets(ev.target) });
  }, true);
  addEventListener("change", ev => {
    if (ignore(ev) || !ev.isTrusted) return;
    const e = ev.target;
    // A dropdown choice replays as a select action, found by the option's visible label.
    if (e.matches("select[multiple]"))
      send({kind: "select", where: locate(e), options: [...e.selectedOptions].map(option => option.label), fallbacks: window.__reshootTargets(e)});
    else if (e.matches("select:not([multiple])") && e.selectedOptions.length)
      send({ kind: "select", where: locate(e), option: e.selectedOptions[0].label, fallbacks: window.__reshootTargets(e) });
    else if (e.matches('input[type=checkbox],input[type=radio]'))
      send({kind: 'check', where: locate(e), checked: e.checked, fallbacks: window.__reshootTargets(e)});
    else if (e.matches('input[type=file]')) {
      const files = [...e.files], where = locate(e), fallbacks = window.__reshootTargets(e);
      if (files.length !== 1 || files[0].size > 20 * 1024 * 1024 || !window.crypto?.subtle) {
        send({kind:'unsupported-upload', message:'Show one synthetic demo file under 20 MB on a secure page. Keep the same file in demo-files/ beside the storyboard.'}); return;
      }
      watch({kind:'upload', where});
      report((async () => {
        const file = files[0], hash = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
        return {kind:'upload', where, fallbacks, name:file.name, sha256:[...new Uint8Array(hash)].map(n => n.toString(16).padStart(2,'0')).join('')};
      })().catch(() => ({kind:'unsupported-upload', message:'The demo file could not be checked. Keep this draft and demonstrate the upload again.'})));
    }
  }, true);
  addEventListener("drop", ev => { if (!ignore(ev) && ev.isTrusted) send({kind: "unsupported-drop", message: 'Record a manual action for this drop, then remove recording_issue.'}); }, true);
  let scrolled = 0, settle;
  addEventListener("scroll", () => {
    const y = document.scrollingElement.scrollTop;
    if (paused || picking) { scrolled = y; return; }
    clearTimeout(settle);
    settle = setTimeout(() => { if (!paused && !picking && Math.abs(y - scrolled) > 40) send({ kind: "scroll", dy: Math.round(y - scrolled) }); scrolled = y; }, 300);
  }, { passive: true });
  const ready = () => {
    scrolled = document.scrollingElement ? document.scrollingElement.scrollTop : 0;
    report({ kind: "page", href: location.href });  // a new page: the action before it may have opened it
    if (window.__reshootToolbar && window === window.top) mountToolbar();
  };
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', ready, {once:true});
  else ready();

  function label(e) {
    if (e.type === 'password') return 'Demo login';
    return (e.getAttribute('aria-label') || e.getAttribute('placeholder') ||
      (e.labels && e.labels[0] ? e.labels[0].innerText : '') || e.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 80);
  }

  function mountToolbar() {
    toolbarHost = document.createElement('reshoot-recorder');
    toolbarHost.style.cssText = 'position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:2147483647';
    toolbarRoot = toolbarHost.attachShadow({mode: 'open'});
    toolbarRoot.innerHTML = `<style>
      :host { color-scheme:light; font:14px/1.4 system-ui,sans-serif; color:#172033 }
      .bar { background:#fff; border:1px solid #cbd5e1; border-radius:16px; padding:12px; box-shadow:0 8px 32px #0003; max-width:90vw }
      .buttons { display:flex; flex-wrap:wrap; gap:6px; align-items:center }
      button,input { font:inherit; padding:8px 10px; border:1px solid #cbd5e1; border-radius:8px; background:#fff; color:#172033 }
      button { cursor:pointer } button:focus-visible,input:focus { outline:2px solid #2563eb }
      [data-do=done] { background:#2563eb; color:white; border-color:#2563eb }
      p { margin:8px 2px 0; font-size:12px } form { margin-top:8px } [hidden] { display:none !important }
    </style><div class="bar" role="region" aria-label="Reshoot recording controls">
      <div class="buttons"><strong>reshoot</strong><button data-do="pause">Pause</button>
      <button data-do="caption">Caption here</button><button data-do="check">Check result</button>
      <button data-do="hover">Hover here</button><button data-do="blur">Hide</button><button data-do="undo">Remove last step</button><button data-do="done">Done</button></div>
      <form hidden><label>Caption <input name="caption" autocomplete="off" maxlength="160"></label><button>Save caption</button></form>
      <p role="status">Recording your task. Use demo data. These controls will not appear in the video.</p></div>`;
    document.body.append(toolbarHost);
    const status = text => { toolbarRoot.querySelector('[role=status]').textContent = text; };
    if (window.__reshootStepMode) {
      toolbarRoot.querySelector('[data-do=blur]').hidden = true;
      toolbarRoot.querySelector('[data-do=caption]').hidden = window.__reshootStepMode === 'replace';
      toolbarRoot.querySelector('[data-do=undo]').textContent = 'Remove last action';
      status('Show the new actions using demo data. Done saves a separate draft for review. Existing result checks stay.');
    }
    const pausedText = 'Paused. Restore the app to the state replay should start from before resuming.';
    if (paused) { toolbarRoot.querySelector('[data-do=pause]').textContent = 'Resume'; status(pausedText); }
    toolbarRoot.addEventListener('click', ev => {
      const button = ev.target.closest('[data-do]');
      if (!button) return;
      const kind = button.dataset.do;
      if (kind === 'pause') { flush(); paused = !paused; remember(paused); button.textContent = paused ? 'Resume' : 'Pause'; status(paused ? pausedText : 'Recording your task.'); }
      if (kind === 'caption') { const form = toolbarRoot.querySelector('form'); form.hidden = !form.hidden; if (!form.hidden) form.querySelector('input').focus(); }
      if (kind === 'hover') { flush(); picking = kind; status('Click the control to record a hover without activating it. Press Escape to cancel.'); }
      if (kind === 'check' || kind === 'blur') { flush(); picking = kind; status(kind === 'check' ? 'Click the result to check. Press Escape to cancel.' : 'Click what should be blurred in every take. Press Escape to cancel.'); }
      if (kind === 'undo') { flush(); report({kind: 'undo'}); status('Last recorded step removed. Restore the app state before repeating that step.'); }
      if (kind === 'done') { flush(); report({kind: 'finish'}); status('Preparing your demo…'); button.disabled = true; }
    });
    toolbarRoot.querySelector('form').addEventListener('submit', ev => {
      ev.preventDefault(); flush(); const form = ev.target, text = form.querySelector('input').value.trim();
      if (text) report({kind: 'caption', text}); form.hidden = true; status('Caption added to the current step.');
    });
    addEventListener('keydown', ev => { if (picking && ev.key === 'Escape') { picking = null; status('Selection cancelled.'); ev.preventDefault(); ev.stopImmediatePropagation(); } }, true);
    for (const kind of ['pointerdown', 'mousedown', 'pointerup', 'mouseup']) {
      addEventListener(kind, ev => { if (picking && !own(ev)) { ev.preventDefault(); ev.stopImmediatePropagation(); } }, true);
    }
    // Select without activating the app's control. The recorder listeners above ignore picking mode.
    addEventListener('click', ev => {
      if (!picking || own(ev)) return;
      ev.preventDefault(); ev.stopImmediatePropagation();
      const element = ev.target, selector = spot(element);
      if (picking === 'hover') { send({kind:'hover', where:locate(element), fallbacks:window.__reshootTargets(element)}); status('Hover added to the story.'); }
      else if (picking === 'blur') { report({kind: 'blur', selector}); status('Selected element will be blurred in every take.'); }
      else {
        let check = {type: 'visible', target: {css: selector}};
        // The start of what it says, as the suggested checks do: a whole panel's words break on the smallest change
        // textContent, as the replay's check reads it, not innerText's line breaks
        const all = (element.textContent || '').trim().replace(/\s+/g, ' ');
        const text = all.length <= 60 ? all : all.slice(0, 60).replace(/\s+\S*$/, '');
        if (element.matches('input[type=checkbox],input[type=radio]')) check = {type: 'checked', target: {css: selector}, checked: element.checked};
        else if (text) check = {type: 'text', target: {css: selector}, contains: text};
        check.fallbacks = window.__reshootTargets(element).filter(value => JSON.stringify(value) !== JSON.stringify(check.target));
        report({kind: 'expect', check}); status('Result check added to the current step.');
      }
      picking = null;
    }, true);
  }
})();
