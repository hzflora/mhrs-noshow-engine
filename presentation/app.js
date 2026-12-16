/* MHRS Modül 3 — Statik Sunum Prova Rehberi İstemci Etkileşimleri
 * Tamamen istemci tarafında çalışır; hiçbir arka uç veya canlı API isteği göndermez.
 */
(function () {
  "use strict";

  var STORAGE_KEY = "mhrs-module3-rehearsal-checks-v1";

  function readSavedChecks() {
    try {
      var raw = window.localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : {};
    } catch (_err) {
      return {};
    }
  }

  function writeSavedChecks(state) {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch (_err) {
      // Depolama kısıtlı ortamlarda sessizce yok say.
    }
  }

  function initMobileNav() {
    var toggle = document.querySelector("[data-nav-toggle]");
    var nav = document.getElementById("primary-nav");
    if (!toggle || !nav) {
      return;
    }
    toggle.addEventListener("click", function () {
      var expanded = toggle.getAttribute("aria-expanded") === "true";
      toggle.setAttribute("aria-expanded", String(!expanded));
      nav.classList.toggle("is-open", !expanded);
    });
  }

  function initChecklists() {
    var boxes = document.querySelectorAll("input[type='checkbox'][data-check-id]");
    if (!boxes.length) {
      return;
    }
    var saved = readSavedChecks();
    boxes.forEach(function (box) {
      var id = box.getAttribute("data-check-id");
      if (id && saved[id]) {
        box.checked = true;
      }
      box.addEventListener("change", function () {
        var current = readSavedChecks();
        if (box.checked) {
          current[id] = true;
        } else {
          delete current[id];
        }
        writeSavedChecks(current);
      });
    });

    var resetButtons = document.querySelectorAll("[data-reset-checks]");
    resetButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var group = btn.getAttribute("data-reset-checks");
        var current = readSavedChecks();
        var selector =
          "[data-checklist-group='" + group + "'] input[type='checkbox'][data-check-id]";
        document.querySelectorAll(selector).forEach(function (box) {
          box.checked = false;
          var id = box.getAttribute("data-check-id");
          if (id) {
            delete current[id];
          }
        });
        writeSavedChecks(current);
      });
    });
  }

  function initKeyboardNavigation() {
    var prevHref = document.body.getAttribute("data-prev-href");
    var nextHref = document.body.getAttribute("data-next-href");
    if (!prevHref && !nextHref) {
      return;
    }
    document.addEventListener("keydown", function (event) {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
        return;
      }
      var tag = (event.target && event.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tag === "BUTTON") {
        return;
      }
      if (event.key === "ArrowLeft" && prevHref) {
        window.location.href = prevHref;
      } else if (event.key === "ArrowRight" && nextHref) {
        window.location.href = nextHref;
      }
    });
  }

  function initPrintButtons() {
    document.querySelectorAll("[data-print-page]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        window.print();
      });
    });
  }

  function initRehearsalTimer() {
    var display = document.querySelector("[data-timer-display]");
    var startBtn = document.querySelector("[data-timer-start]");
    var pauseBtn = document.querySelector("[data-timer-pause]");
    var resetBtn = document.querySelector("[data-timer-reset]");
    if (!display || !startBtn || !pauseBtn || !resetBtn) {
      return;
    }

    var seconds = 0;
    var timerId = null;

    function render() {
      var mins = String(Math.floor(seconds / 60)).padStart(2, "0");
      var secs = String(seconds % 60).padStart(2, "0");
      display.textContent = mins + ":" + secs;
    }

    startBtn.addEventListener("click", function () {
      if (timerId !== null) {
        return;
      }
      timerId = window.setInterval(function () {
        seconds += 1;
        render();
      }, 1000);
    });

    pauseBtn.addEventListener("click", function () {
      if (timerId !== null) {
        window.clearInterval(timerId);
        timerId = null;
      }
    });

    resetBtn.addEventListener("click", function () {
      if (timerId !== null) {
        window.clearInterval(timerId);
        timerId = null;
      }
      seconds = 0;
      render();
    });

    render();
  }

  document.addEventListener("DOMContentLoaded", function () {
    initMobileNav();
    initChecklists();
    initKeyboardNavigation();
    initPrintButtons();
    initRehearsalTimer();
  });
})();
