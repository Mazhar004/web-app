(() => {
  const field = document.querySelector("main input[type=search]");
  if (!field) return;

  const shortcut = document.querySelector("[data-modifier]");
  if (shortcut && /Mac|iPhone|iPad/.test(navigator.platform)) shortcut.textContent = "⌘";
  document.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey) return;
    const command = event.metaKey || event.ctrlKey;
    const focusKey = command && event.key.toLowerCase() === "k";
    const slash = event.key === "/" && !command && !event.target.isContentEditable &&
      !event.target.closest("input, textarea, select");
    if (!focusKey && !slash) return;
    event.preventDefault();
    field.focus();
    field.select();
  });

  const form = field.closest("[data-lookup]");
  if (!form) return;
  const loading = document.querySelector("[data-loading]");
  const output = document.querySelector("[data-output]");
  const submit = form.querySelector("button[type=submit]");
  const status = document.querySelector("[data-search-status]");

  function setBusy(busy) {
    submit.disabled = busy;
    field.readOnly = busy;
    form.setAttribute("aria-busy", String(busy));
    status.textContent = busy ? form.dataset.progress : "";
    loading.hidden = !busy;
    output.hidden = busy;
  }

  form.addEventListener("submit", event => {
    if (submit.disabled) {
      event.preventDefault();
      return;
    }
    field.value = field.value.trim();
    if (!field.value) {
      event.preventDefault();
      field.reportValidity();
      return;
    }
    setBusy(true);
  });
  // Restore controls on history navigation, including pages kept in the back/forward cache.
  window.addEventListener("pageshow", () => setBusy(false));

  document.querySelectorAll("[data-example]").forEach(button => {
    button.addEventListener("click", () => {
      if (submit.disabled) return;
      field.value = button.dataset.example;
      form.requestSubmit();
    });
  });
  const copy = document.querySelector("[data-copy-ip]");
  if (copy && window.isSecureContext && navigator.clipboard) {
    copy.hidden = false;
    const message = copy.querySelector("span");
    let reset;
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(copy.dataset.copyIp);
        message.textContent = "Copied";
      } catch {
        message.textContent = "Copy failed";
      }
      clearTimeout(reset);
      reset = setTimeout(() => { message.textContent = "Copy IP"; }, 2500);
    });
  }
})();
