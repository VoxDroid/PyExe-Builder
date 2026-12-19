"use strict";

(function () {
  var root = document.documentElement;
  var themeToggle = document.getElementById("theme-toggle");
  var previewImg = document.getElementById("ui-preview-img");
  var segButtons = document.querySelectorAll(".seg-btn");

  var WINDOWS_RESERVED = new Set([
    "CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
    "COM0", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT0", "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"
  ]);
  var MODULE_PATTERN = /^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$/;

  function applyTheme(theme) {
    var normalized = theme === "dark" ? "dark" : "light";
    root.setAttribute("data-theme", normalized);
    if (themeToggle) {
      themeToggle.textContent = normalized === "dark" ? "Drafting Paper" : "Graphite Bench";
      themeToggle.setAttribute("aria-pressed", normalized === "dark" ? "true" : "false");
    }
    try {
      window.localStorage.setItem("pyexe_theme", normalized);
    } catch (_) {
      // Ignore storage failures in restricted contexts
    }
    setPreviewImage(normalized);
  }

  function setPreviewImage(theme) {
    if (!previewImg) {
      return;
    }
    previewImg.src = theme === "dark" ? "assets/ui_dark.png" : "assets/ui_light.png";
    previewImg.alt =
      theme === "dark"
        ? "PyExe-Builder desktop workbench in Graphite Bench dark theme"
        : "PyExe-Builder desktop workbench in Drafting Paper light theme";
    segButtons.forEach(function (btn) {
      var active = btn.getAttribute("data-preview") === theme;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }

  var initialTheme = "light";
  try {
    var saved = window.localStorage.getItem("pyexe_theme");
    if (saved === "dark" || saved === "light") {
      initialTheme = saved;
    } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      initialTheme = "dark";
    }
  } catch (_) {
    initialTheme = "light";
  }
  applyTheme(initialTheme);

  if (themeToggle) {
    themeToggle.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next);
    });
  }

  segButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var target = btn.getAttribute("data-preview") || "light";
      setPreviewImage(target);
    });
  });

  // Interactive PyInstaller Command Lab
  var form = document.getElementById("cmd-form");
  var scriptEl = document.getElementById("lab-script");
  var nameEl = document.getElementById("lab-name");
  var platformEl = document.getElementById("lab-platform");
  var debugEl = document.getElementById("lab-debug");
  var collectEl = document.getElementById("lab-collect");
  var excludeEl = document.getElementById("lab-exclude");
  var onefileEl = document.getElementById("lab-onefile");
  var windowedEl = document.getElementById("lab-windowed");
  var uacEl = document.getElementById("lab-uac");
  var cleanEl = document.getElementById("lab-clean");
  var stripEl = document.getElementById("lab-strip");
  var noupxEl = document.getElementById("lab-noupx");
  var previewEl = document.getElementById("lab-preview");
  var noticeEl = document.getElementById("lab-notice");
  var copyBtn = document.getElementById("copy-lab-cmd");
  var isCommandValid = false;
  var currentWarningsText = "";
  var copyTimer = null;

  function validateName(raw) {
    var cleaned = (raw || "").trim();
    if (!cleaned) {
      return { ok: false, error: "Executable name cannot be empty." };
    }
    if (cleaned.indexOf("..") !== -1 || cleaned.indexOf("/") !== -1 || cleaned.indexOf("\\") !== -1) {
      return { ok: false, error: "Executable name cannot contain '..' or path separators." };
    }
    if (cleaned.endsWith(".")) {
      return { ok: false, error: "Executable name cannot end with a trailing dot." };
    }
    if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(cleaned)) {
      return {
        ok: false,
        error: "Executable name must start with a letter/digit and use only A-Z, 0-9, '.', '_', or '-'."
      };
    }
    var stem = cleaned.split(".")[0].toUpperCase();
    if (WINDOWS_RESERVED.has(stem)) {
      return { ok: false, error: "Executable name uses a reserved Windows device name: " + stem + "." };
    }
    return { ok: true, value: cleaned };
  }

  function parseModuleList(raw, label) {
    var parts = (raw || "").split(/[,\s]+/).map(function (s) { return s.trim(); }).filter(Boolean);
    var seen = new Set();
    var out = [];
    for (var i = 0; i < parts.length; i++) {
      var item = parts[i];
      if (!MODULE_PATTERN.test(item)) {
        return { ok: false, error: "Invalid " + label + " module name: " + item + "." };
      }
      if (!seen.has(item)) {
        seen.add(item);
        out.push(item);
      }
    }
    return { ok: true, values: out };
  }

  function quoteWin32Arg(arg) {
    var needQuote = arg === "" || /[\s\t"]/.test(arg);
    if (!needQuote) {
      return arg;
    }
    var out = '"';
    var bsCount = 0;
    for (var i = 0; i < arg.length; i++) {
      var ch = arg.charAt(i);
      if (ch === "\\") {
        bsCount += 1;
      } else if (ch === '"') {
        out += "\\".repeat(bsCount * 2 + 1) + '"';
        bsCount = 0;
      } else {
        if (bsCount > 0) {
          out += "\\".repeat(bsCount);
          bsCount = 0;
        }
        out += ch;
      }
    }
    if (bsCount > 0) {
      out += "\\".repeat(bsCount * 2);
    }
    out += '"';
    return out;
  }

  function quoteArg(arg, platformName) {
    if (platformName === "win32") {
      return quoteWin32Arg(arg);
    }
    if (/^[A-Za-z0-9_@%+=:,./-]+$/.test(arg)) {
      return arg;
    }
    return "'" + arg.replace(/'/g, "'\"'\"'") + "'";
  }

  function scriptParentDir(scriptPath, sep) {
    var normalized = scriptPath.replace(/[\\/]+/g, sep);
    var idx = normalized.lastIndexOf(sep);
    if (idx <= 0) {
      return "";
    }
    return normalized.slice(0, idx);
  }

  function setError(el, message) {
    if (el) {
      el.setAttribute("aria-invalid", "true");
    }
    isCommandValid = false;
    currentWarningsText = message;
    previewEl.textContent = "# " + message;
    if (noticeEl) {
      noticeEl.textContent = message;
    }
    if (copyBtn) {
      copyBtn.disabled = true;
    }
  }

  function updateCommand() {
    if (!previewEl || !scriptEl || !nameEl || !platformEl || !debugEl) {
      return;
    }
    var script = scriptEl.value.trim();
    var platformName = platformEl.value;
    var nameCheck = validateName(nameEl.value);
    var notices = [];

    scriptEl.setAttribute("aria-invalid", "false");
    nameEl.setAttribute("aria-invalid", "false");
    if (collectEl) {
      collectEl.setAttribute("aria-invalid", "false");
    }
    if (excludeEl) {
      excludeEl.setAttribute("aria-invalid", "false");
    }

    var baseName = script.split(/[\\/]/).pop() || "";
    if (!script || !/^[^.].*\.(py|pyw)$/i.test(baseName)) {
      setError(scriptEl, "Target script must have a valid filename ending in .py or .pyw.");
      return;
    }

    if (!nameCheck.ok) {
      setError(nameEl, nameCheck.error);
      return;
    }

    var collectRes = parseModuleList(collectEl ? collectEl.value : "", "collect-all");
    if (!collectRes.ok) {
      setError(collectEl, collectRes.error);
      return;
    }

    var excludeRes = parseModuleList(excludeEl ? excludeEl.value : "", "exclude-module");
    if (!excludeRes.ok) {
      setError(excludeEl, excludeRes.error);
      return;
    }

    var safeName = nameCheck.value;
    var sep = platformName === "win32" ? "\\" : "/";
    var parent = scriptParentDir(script, sep);
    var workRoot = (parent ? parent + sep : "") + "build" + sep + safeName;
    var args = [
      platformName === "win32" ? "python.exe" : "python3",
      "-m",
      "PyInstaller",
      "--noconfirm",
      "--name=" + safeName,
      "--specpath=" + workRoot,
      "--workpath=" + workRoot + sep + "work",
      onefileEl && onefileEl.checked ? "--onefile" : "--onedir",
      windowedEl && windowedEl.checked ? "--windowed" : "--console"
    ];

    if (uacEl && uacEl.checked) {
      if (platformName === "win32") {
        args.push("--uac-admin");
      } else {
        notices.push("--uac-admin is Windows-only and automatically skipped on " + platformName + ".");
      }
    }
    if (debugEl.value !== "none") {
      args.push("--debug=" + debugEl.value);
    }
    if (stripEl && stripEl.checked) {
      args.push("--strip");
      if (platformName === "win32") {
        notices.push("--strip is not recommended on Windows builds.");
      }
    }
    if (noupxEl && noupxEl.checked) {
      args.push("--noupx");
    }
    if (cleanEl && cleanEl.checked) {
      args.push("--clean");
    }
    collectRes.values.forEach(function (pkg) {
      args.push("--collect-all=" + pkg);
    });
    excludeRes.values.forEach(function (mod) {
      args.push("--exclude-module=" + mod);
    });
    args.push(script);

    isCommandValid = true;
    currentWarningsText = notices.join(" ");
    previewEl.textContent = args
      .map(function (item) {
        return quoteArg(item, platformName);
      })
      .join(" ");

    if (copyBtn) {
      copyBtn.disabled = false;
    }
    if (noticeEl) {
      noticeEl.textContent = currentWarningsText;
    }
  }

  function fallbackCopy(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (_) {
      ok = false;
    }
    document.body.removeChild(area);
    return ok;
  }

  function announceCopy(success) {
    if (copyBtn) {
      copyBtn.textContent = success ? "Copied" : "Copy failed";
    }
    if (noticeEl) {
      var msg = success ? "Command copied to clipboard." : "Clipboard copy failed.";
      noticeEl.textContent = currentWarningsText ? msg + " " + currentWarningsText : msg;
    }
    if (copyTimer !== null) {
      window.clearTimeout(copyTimer);
    }
    copyTimer = window.setTimeout(function () {
      if (copyBtn) {
        copyBtn.textContent = "Copy";
      }
      if (noticeEl) {
        noticeEl.textContent = currentWarningsText;
      }
      copyTimer = null;
    }, 1600);
  }

  if (form) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      updateCommand();
    });
    form.addEventListener("input", updateCommand);
    form.addEventListener("change", updateCommand);
  }

  if (copyBtn && previewEl) {
    copyBtn.addEventListener("click", function () {
      if (!isCommandValid) {
        return;
      }
      var text = previewEl.textContent || "";
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        navigator.clipboard
          .writeText(text)
          .then(function () {
            announceCopy(true);
          })
          .catch(function () {
            announceCopy(fallbackCopy(text));
          });
      } else {
        announceCopy(fallbackCopy(text));
      }
    });
  }

  updateCommand();
})();
