import { CODELAB_STEPS } from "./codelab-data.js";

// Conditionally load Popover polyfill ONLY when native support is missing
if (!Object.hasOwn(HTMLElement.prototype, "popover")) {
  import("https://unpkg.com/@oddbird/popover-polyfill@latest/dist/popover.min.js").catch(() => {});
}

const STORAGE_STEP_KEY = "devfest-gt-2026-step";
const STORAGE_DONE_KEY = "devfest-gt-2026-done";
const STORAGE_CHECKS_KEY = "devfest-gt-2026-checks";
const COLOR_SCHEME_KEY = "color-scheme";

const state = {
  currentStep: 0,
  visited: new Set(loadJson(STORAGE_DONE_KEY, [0])),
  checks: loadJson(STORAGE_CHECKS_KEY, {})
};

// Strictly in-memory session variables for customizing shell commands before copying.
// NEVER written to localStorage, sessionStorage, cookies, or sent over the network.
const VAR_DEFAULTS = {
  PROJECT_ID: "your-gcp-project-id",
  REGION: "asia-southeast1",
  CLOUD_REPO: "your-cloud-repo-name"
};

const sessionVars = {
  PROJECT_ID: "",
  REGION: "",
  CLOUD_REPO: ""
};

function resolveCode(template) {
  return template.replace(/\{\{(PROJECT_ID|REGION|CLOUD_REPO)\}\}/g, (_, key) => {
    const raw = (sessionVars[key] || "").trim();
    return raw || VAR_DEFAULTS[key];
  });
}

function syncAllLiveCodeBlocks() {
  document.querySelectorAll("code[data-template]").forEach((codeEl) => {
    codeEl.textContent = resolveCode(codeEl.dataset.template);
  });
}

const els = {
  stepList: document.getElementById("step-list"),
  stepHeading: document.getElementById("step-heading"),
  stepBadge: document.getElementById("step-badge"),
  stepDuration: document.getElementById("step-duration"),
  stepBody: document.getElementById("step-body"),
  stepCounter: document.getElementById("step-counter"),
  timeRemaining: document.getElementById("time-remaining"),
  progressFill: document.getElementById("progress-fill"),
  prevBtn: document.getElementById("prev-btn"),
  nextBtn: document.getElementById("next-btn"),
  nextBtnLabel: document.getElementById("next-btn-label"),
  themeToggle: document.getElementById("theme-toggle"),
  drawer: document.getElementById("step-drawer"),
  drawerOpen: document.getElementById("drawer-open"),
  drawerClose: document.getElementById("drawer-close"),
  topbar: document.getElementById("topbar"),
  main: document.getElementById("main-content"),
  toastRegion: document.getElementById("toast-region"),
  srLive: document.getElementById("sr-live")
};

function loadJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function saveJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage failures in restricted contexts
  }
}

/* ==========================================================================
   Theme Toggle (defaults to Light theme; switches cleanly to Dark & syncs tabs)
   ========================================================================== */
function getColorSchemeMeta() {
  return document.querySelector('meta[name="color-scheme"]');
}

function getStoredScheme() {
  try {
    const val = localStorage.getItem(COLOR_SCHEME_KEY);
    return val === "dark" || val === "light" ? val : null;
  } catch {
    return null;
  }
}

function applyScheme(value) {
  const meta = getColorSchemeMeta();
  if (meta) {
    meta.content = value ?? "light";
  }
}

els.themeToggle.addEventListener("click", () => {
  const rendered = getStoredScheme() ?? "light";
  const target = rendered === "dark" ? "light" : "dark";

  if (target === "light") {
    try {
      localStorage.removeItem(COLOR_SCHEME_KEY);
    } catch {}
    applyScheme("light");
  } else {
    try {
      localStorage.setItem(COLOR_SCHEME_KEY, "dark");
    } catch {}
    applyScheme("dark");
  }
});

window.addEventListener("storage", (event) => {
  if (event.key === COLOR_SCHEME_KEY) {
    applyScheme(event.newValue);
  }
});

/* ==========================================================================
   Accessible Toast Notifications (popover="manual" + ariaNotify / aria-live)
   ========================================================================== */
let activeToastTimer = null;

function announceStatus(message) {
  if (typeof document.ariaNotify === "function") {
    document.ariaNotify(message);
  } else if (els.srLive) {
    els.srLive.textContent = "";
    window.setTimeout(() => {
      els.srLive.textContent = message;
    }, 30);
  }
}

function showToast(message, triggerEl = null) {
  // Remove previous toast cleanly
  els.toastRegion.querySelectorAll(".toast").forEach((node) => {
    try {
      if (node.matches(":popover-open")) node.hidePopover();
    } catch {}
    node.remove();
  });

  const toast = document.createElement("div");
  const toastId = `toast-${Date.now()}`;
  toast.id = toastId;
  toast.className = "toast";
  toast.setAttribute("popover", "manual");

  const msgSpan = document.createElement("span");
  msgSpan.textContent = message;

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "toast-close";
  closeBtn.setAttribute("popovertarget", toastId);
  closeBtn.setAttribute("popovertargetaction", "hide");
  closeBtn.setAttribute("aria-label", "Close notification");
  closeBtn.textContent = "×";

  const dismiss = (returnFocus) => {
    if (activeToastTimer) {
      clearTimeout(activeToastTimer);
      activeToastTimer = null;
    }
    try {
      if (toast.matches(":popover-open")) toast.hidePopover();
    } catch {}
    toast.remove();
    if (returnFocus && triggerEl && typeof triggerEl.focus === "function") {
      triggerEl.focus();
    }
  };

  closeBtn.addEventListener("click", () => dismiss(true));

  toast.append(msgSpan, closeBtn);
  els.toastRegion.append(toast);

  try {
    toast.showPopover();
  } catch {
    toast.classList.add(":popover-open");
  }

  announceStatus(message);

  // Pause auto-dismiss while focus is inside the toast
  const scheduleDismiss = () => {
    if (activeToastTimer) clearTimeout(activeToastTimer);
    activeToastTimer = window.setTimeout(() => {
      if (toast.contains(document.activeElement)) {
        scheduleDismiss();
        return;
      }
      dismiss(false);
    }, 3500);
  };
  scheduleDismiss();
}

/* ==========================================================================
   Responsive Sidebar / Mobile Top-Layer Swipeable Drawer (navigation-drawer)
   ========================================================================== */
const desktopQuery = window.matchMedia("(min-width: 960px)");
const drawerScroller = els.drawer.querySelector(".Drawer-scroller");
const drawerSheet = els.drawer.querySelector(".Drawer-sheet");

function syncDrawerRole() {
  if (desktopQuery.matches) {
    // Acting as always-visible desktop sidebar: remove dialog role and clear inert
    els.drawer.removeAttribute("role");
    els.drawer.removeAttribute("aria-modal");
    els.main.inert = false;
    els.topbar.inert = false;
    els.drawerOpen.setAttribute("aria-expanded", "false");
    try {
      if (els.drawer.matches(":popover-open")) els.drawer.hidePopover();
    } catch {}
  } else {
    els.drawer.setAttribute("role", "dialog");
  }
}

desktopQuery.addEventListener("change", syncDrawerRole);
syncDrawerRole();

async function openMobileDrawer() {
  if (desktopQuery.matches) return;
  try {
    els.drawer.showPopover();
  } catch {
    els.drawer.classList.add(":popover-open");
  }
  els.main.inert = true;
  els.topbar.inert = true;
  els.drawer.setAttribute("aria-modal", "true");

  if (!CSS.supports("scroll-initial-target", "nearest")) {
    drawerScroller.scrollTo({ left: drawerScroller.offsetWidth, behavior: "instant" });
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  }

  drawerScroller.scrollTo({ left: 0, behavior: "auto" });
}

function closeMobileDrawer() {
  if (desktopQuery.matches || !els.drawer.hasAttribute("aria-modal")) return;
  drawerScroller.scrollTo({ left: drawerScroller.offsetWidth, behavior: "auto" });
}

function onDrawerOpened() {
  if (desktopQuery.matches) return;
  els.drawerOpen.setAttribute("aria-expanded", "true");
}

function onDrawerClosed() {
  if (desktopQuery.matches || !els.drawer.hasAttribute("aria-modal")) return;
  try {
    els.drawer.hidePopover();
  } catch {
    els.drawer.classList.remove(":popover-open");
  }
  els.main.inert = false;
  els.topbar.inert = false;
  els.drawer.removeAttribute("aria-modal");
  els.drawerOpen.setAttribute("aria-expanded", "false");
  els.drawerOpen.focus();
}

const visibleThreshold = Math.min(0.01, 1 / Math.max(window.innerWidth, 320));
const drawerObserver = new IntersectionObserver(
  (entries) => {
    const entry = entries.at(-1);
    if (!entry) return;
    if (entry.intersectionRatio < visibleThreshold) onDrawerClosed();
    if (entry.intersectionRatio >= 0.99) onDrawerOpened();
  },
  { root: els.drawer, threshold: [visibleThreshold, 0.99] }
);
drawerObserver.observe(drawerSheet);

if (!CSS.supports("animation-timeline: scroll()")) {
  drawerScroller.addEventListener("scroll", () => {
    if (desktopQuery.matches) return;
    const width = drawerSheet.offsetWidth || 1;
    const ratio = Math.max(0, Math.min(1, 1 - drawerScroller.scrollLeft / width));
    els.drawer.style.setProperty("--drawer-backdrop", String(ratio));
  });
}

els.drawerOpen.addEventListener("click", openMobileDrawer);
els.drawerClose.addEventListener("click", closeMobileDrawer);
els.drawer.addEventListener("click", (event) => {
  if (!desktopQuery.matches && !drawerSheet.contains(event.target)) {
    closeMobileDrawer();
  }
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !desktopQuery.matches && els.drawer.hasAttribute("aria-modal")) {
    closeMobileDrawer();
  }
});

/* ==========================================================================
   Block Rendering & Stepper Navigation
   ========================================================================== */
function renderCodeBlock(block, idx) {
  const wrap = document.createElement("div");
  wrap.className = `code-block${block.isPrompt ? " is-prompt" : ""}`;

  const header = document.createElement("div");
  header.className = "code-header";

  const title = document.createElement("span");
  title.className = "code-title";
  title.textContent = block.label || "Code";

  const tag = document.createElement("span");
  tag.className = "code-tag";
  tag.textContent = block.isPrompt ? "ANTIGRAVITY PROMPT" : (block.lang || "text").toUpperCase();
  title.append(tag);

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "copy-btn";
  copyBtn.setAttribute("aria-label", `Copy ${block.label || `snippet ${idx + 1}`}`);
  copyBtn.textContent = block.isPrompt ? "Copy Prompt" : "Copy";

  copyBtn.addEventListener("click", async () => {
    const resolvedText = resolveCode(block.code);
    try {
      await navigator.clipboard.writeText(resolvedText);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = resolvedText;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.append(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    const orig = block.isPrompt ? "Copy Prompt" : "Copy";
    copyBtn.textContent = "Copied!";
    copyBtn.classList.add("copied");
    showToast(`Copied: ${block.label || "snippet"}`, copyBtn);
    window.setTimeout(() => {
      copyBtn.textContent = orig;
      copyBtn.classList.remove("copied");
    }, 2000);
  });

  header.append(title, copyBtn);

  const pre = document.createElement("pre");
  const code = document.createElement("code");
  code.dataset.template = block.code;
  code.textContent = resolveCode(block.code);
  pre.append(code);

  wrap.append(header, pre);
  return wrap;
}

function renderBlock(block, idx) {
  switch (block.type) {
    case "h2": {
      const h2 = document.createElement("h2");
      h2.textContent = block.text;
      return h2;
    }
    case "h3": {
      const h3 = document.createElement("h3");
      h3.textContent = block.text;
      return h3;
    }
    case "p": {
      const p = document.createElement("p");
      p.innerHTML = block.html;
      return p;
    }
    case "ul":
    case "ol": {
      const list = document.createElement(block.type);
      for (const item of block.items) {
        const li = document.createElement("li");
        li.innerHTML = item;
        list.append(li);
      }
      return list;
    }
    case "config": {
      const panel = document.createElement("div");
      panel.className = "config-panel";

      const header = document.createElement("div");
      header.className = "config-header";

      const title = document.createElement("p");
      title.className = "config-title";
      title.textContent = block.title || "Customize commands before copying";

      const resetBtn = document.createElement("button");
      resetBtn.type = "button";
      resetBtn.className = "config-reset-btn";
      resetBtn.textContent = "Clear inputs";

      header.append(title, resetBtn);

      const privacyId = `config-privacy-${idx}`;
      const privacy = document.createElement("p");
      privacy.id = privacyId;
      privacy.className = "config-privacy";
      privacy.textContent =
        "🔒 Privacy note: Values stay in browser memory only while this page is open - no data is saved or sent anywhere.";

      const grid = document.createElement("div");
      grid.className = "config-grid";

      const inputs = [];
      for (const field of block.fields) {
        const wrap = document.createElement("div");
        wrap.className = "config-field";

        const inputId = `var-${field.key}-${idx}`;
        const label = document.createElement("label");
        label.setAttribute("for", inputId);
        label.textContent = field.label;

        const input = document.createElement("input");
        input.type = "text";
        input.id = inputId;
        input.placeholder = field.placeholder || VAR_DEFAULTS[field.key] || "";
        input.value = sessionVars[field.key] || "";
        input.autocomplete = "off";
        input.spellcheck = false;
        input.setAttribute("aria-describedby", privacyId);

        input.addEventListener("input", () => {
          sessionVars[field.key] = input.value;
          syncAllLiveCodeBlocks();
        });

        inputs.push({ input, key: field.key });
        wrap.append(label, input);
        grid.append(wrap);
      }

      resetBtn.addEventListener("click", () => {
        for (const { input, key } of inputs) {
          sessionVars[key] = "";
          input.value = "";
        }
        syncAllLiveCodeBlocks();
      });

      panel.append(header, privacy, grid);
      return panel;
    }
    case "code":
      return renderCodeBlock(block, idx);
    case "callout": {
      const box = document.createElement("div");
      box.className = `callout ${block.variant || "info"}`;
      const title = document.createElement("p");
      title.className = "callout-title";
      title.textContent = block.title;
      const body = document.createElement("p");
      body.innerHTML = block.html;
      box.append(title, body);
      return box;
    }
    case "hero": {
      const fig = document.createElement("figure");
      fig.className = "hero-mascot";
      const img = document.createElement("img");
      img.src = block.src;
      img.alt = block.alt;
      img.width = 148;
      img.height = 148;
      img.decoding = "async";
      const copy = document.createElement("figcaption");
      copy.className = "hero-mascot-copy";
      copy.innerHTML = block.html;
      fig.append(img, copy);
      return fig;
    }
    case "diagram": {
      const fig = document.createElement("figure");
      fig.className = "arch-figure";
      const img = document.createElement("img");
      img.src = block.src;
      img.alt = block.alt;
      img.decoding = "async";
      fig.append(img);
      if (block.caption) {
        const cap = document.createElement("figcaption");
        cap.textContent = block.caption;
        fig.append(cap);
      }
      return fig;
    }
    case "toolkit": {
      const grid = document.createElement("div");
      grid.className = "toolkit-grid";
      for (const item of block.items) {
        const card = document.createElement("div");
        card.className = "toolkit-card";
        const h3 = document.createElement("h3");
        h3.textContent = item.name;
        const p = document.createElement("p");
        p.textContent = item.desc;
        const links = document.createElement("div");
        links.className = "toolkit-links";
        for (const l of item.links) {
          const a = document.createElement("a");
          a.href = l.url;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.textContent = `${l.label} ↗`;
          links.append(a);
        }
        card.append(h3, p, links);
        grid.append(card);
      }
      return grid;
    }
    case "agents": {
      const grid = document.createElement("div");
      grid.className = "agent-grid";
      for (const agent of block.items) {
        const card = document.createElement("div");
        card.className = "agent-card";
        const tag = document.createElement("span");
        tag.className = "role-tag";
        tag.textContent = agent.role;
        const h3 = document.createElement("h3");
        h3.textContent = agent.name;
        const p = document.createElement("p");
        p.textContent = agent.desc;
        card.append(tag, h3, p);
        grid.append(card);
      }
      return grid;
    }
    case "takeaways": {
      const grid = document.createElement("div");
      grid.className = "takeaway-grid";
      for (const item of block.items) {
        const card = document.createElement("section");
        card.className = `takeaway-card accent-${item.accent || "blue"}`;
        const h2 = document.createElement("h2");
        h2.textContent = item.title;
        const ul = document.createElement("ul");
        for (const bullet of item.bullets) {
          const li = document.createElement("li");
          li.innerHTML = bullet;
          ul.append(li);
        }
        card.append(h2, ul);
        grid.append(card);
      }
      return grid;
    }
    case "table": {
      const wrap = document.createElement("div");
      wrap.className = "table-wrap";
      const table = document.createElement("table");
      if (block.caption) {
        const cap = document.createElement("caption");
        cap.textContent = block.caption;
        table.append(cap);
      }
      const thead = document.createElement("thead");
      const headRow = document.createElement("tr");
      for (const col of block.headers) {
        const th = document.createElement("th");
        th.scope = "col";
        th.textContent = col;
        headRow.append(th);
      }
      thead.append(headRow);
      table.append(thead);

      const tbody = document.createElement("tbody");
      for (const row of block.rows) {
        const tr = document.createElement("tr");
        for (const cell of row) {
          const td = document.createElement("td");
          td.textContent = cell;
          tr.append(td);
        }
        tbody.append(tr);
      }
      table.append(tbody);
      wrap.append(table);
      return wrap;
    }
    case "checklist": {
      const box = document.createElement("div");
      box.className = "checklist";
      block.items.forEach((labelText, itemIdx) => {
        const key = `${block.id}-${itemIdx}`;
        const inputId = `chk-${key}`;
        const label = document.createElement("label");
        label.className = "check-item";
        label.setAttribute("for", inputId);

        const input = document.createElement("input");
        input.type = "checkbox";
        input.id = inputId;
        input.checked = Boolean(state.checks[key]);
        input.addEventListener("change", () => {
          state.checks[key] = input.checked;
          saveJson(STORAGE_CHECKS_KEY, state.checks);
        });

        const span = document.createElement("span");
        span.textContent = labelText;

        label.append(input, span);
        box.append(label);
      });
      return box;
    }
    case "botfather": {
      const chat = document.createElement("div");
      chat.className = "botfather-chat";
      chat.setAttribute("aria-label", "Example Telegram @BotFather conversation");
      for (const msg of block.messages) {
        const bubble = document.createElement("div");
        bubble.className = `chat-bubble ${msg.role}`;
        const sender = document.createElement("span");
        sender.className = "chat-sender";
        sender.textContent = msg.sender;
        const text = document.createElement("span");
        text.textContent = msg.text;
        bubble.append(sender, text);
        chat.append(bubble);
      }
      return chat;
    }
    default:
      return document.createTextNode("");
  }
}

function renderSidebar() {
  els.stepList.innerHTML = "";
  CODELAB_STEPS.forEach((step, idx) => {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "step-btn";

    const isCurrent = idx === state.currentStep;
    const isDone = state.visited.has(idx) && !isCurrent && idx < state.currentStep;
    if (isDone) btn.classList.add("is-done");
    if (isCurrent) btn.setAttribute("aria-current", "step");

    const num = document.createElement("span");
    num.className = "step-num";
    num.textContent = isDone ? "✓" : String(idx + 1);

    const label = document.createElement("span");
    label.className = "step-label";
    label.textContent = step.title;

    const min = document.createElement("span");
    min.className = "step-min";
    min.textContent = `${step.duration}m`;

    btn.append(num, label, min);
    btn.addEventListener("click", () => {
      goToStep(idx, true);
      closeMobileDrawer();
    });

    li.append(btn);
    els.stepList.append(li);
  });
}

function goToStep(index, moveFocus = false) {
  const clamped = Math.max(0, Math.min(CODELAB_STEPS.length - 1, index));
  state.currentStep = clamped;
  state.visited.add(clamped);
  saveJson(STORAGE_STEP_KEY, clamped);
  saveJson(STORAGE_DONE_KEY, Array.from(state.visited));

  const step = CODELAB_STEPS[clamped];
  const total = CODELAB_STEPS.length;

  // Update URL hash without scrolling jump
  if (window.location.hash !== `#${clamped}`) {
    history.replaceState(null, "", `#${clamped}`);
  }

  // Update unique document <title> on SPA transition (WCAG 2.4.2)
  document.title = `Step ${clamped + 1}: ${step.title} | DevFest George Town 2026 Codelab`;

  // Remaining time
  const remainingMins = CODELAB_STEPS.slice(clamped).reduce((sum, s) => sum + s.duration, 0);
  els.timeRemaining.textContent = `${remainingMins} min remaining`;
  els.progressFill.style.width = `${Math.round(((clamped + 1) / total) * 100)}%`;

  els.stepBadge.textContent = `Step ${clamped + 1} of ${total}`;
  els.stepDuration.textContent = `${step.duration} min`;
  els.stepHeading.textContent = step.title;
  els.stepCounter.textContent = `${clamped + 1} / ${total}`;

  // Render content blocks
  els.stepBody.innerHTML = "";
  step.blocks.forEach((block, i) => {
    els.stepBody.append(renderBlock(block, i));
  });

  // Pagination button states (use aria-disabled so keyboard focus isn't lost)
  const atStart = clamped === 0;
  const atEnd = clamped === total - 1;
  els.prevBtn.setAttribute("aria-disabled", String(atStart));
  els.nextBtn.setAttribute("aria-disabled", String(atEnd));
  els.nextBtnLabel.textContent = atEnd ? "Done" : "Next";

  renderSidebar();

  window.scrollTo({ top: 0, behavior: "auto" });
  if (moveFocus) {
    els.stepHeading.focus();
  }
}

els.prevBtn.addEventListener("click", () => {
  if (state.currentStep > 0) goToStep(state.currentStep - 1, true);
});

els.nextBtn.addEventListener("click", () => {
  if (state.currentStep < CODELAB_STEPS.length - 1) {
    goToStep(state.currentStep + 1, true);
  }
});

// Keyboard shortcuts (Left/Right arrow when not focused inside inputs)
document.addEventListener("keydown", (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey) return;
  const tag = document.activeElement?.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "BUTTON" || tag === "A") return;
  if (event.key === "ArrowRight" && state.currentStep < CODELAB_STEPS.length - 1) {
    goToStep(state.currentStep + 1, true);
  } else if (event.key === "ArrowLeft" && state.currentStep > 0) {
    goToStep(state.currentStep - 1, true);
  }
});

window.addEventListener("hashchange", () => {
  const parsed = Number.parseInt(window.location.hash.replace("#", ""), 10);
  if (!Number.isNaN(parsed) && parsed !== state.currentStep) {
    goToStep(parsed, false);
  }
});

// Initialize from URL hash or persisted step
function init() {
  const hashNum = Number.parseInt(window.location.hash.replace("#", ""), 10);
  const saved = loadJson(STORAGE_STEP_KEY, 0);
  const startStep = !Number.isNaN(hashNum) ? hashNum : saved;
  goToStep(startStep, false);
}

init();
