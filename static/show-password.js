/*
show-password.js - a "Show" button next to every password box.
NIST SP 800-63B: services should let people view the password they are typing, which cuts
typing mistakes in long passphrases. This is a separate file, never inline JavaScript, so the
Content Security Policy (scripts only from this app) still blocks any injected script.
Without JavaScript the forms work exactly as before (progressive enhancement).
*/
document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll('input[type="password"]').forEach(function (box) {
    var wrap = document.createElement("span");          // keeps the box and its button on one row
    wrap.className = "password-wrap";
    box.parentNode.insertBefore(wrap, box);
    wrap.appendChild(box);

    var button = document.createElement("button");
    button.type = "button";                              // not "submit": it must never send the form
    button.className = "btn ghost small";
    button.textContent = "Show";
    wrap.appendChild(button);

    button.addEventListener("click", function () {
      var hidden = box.type === "password";
      box.type = hidden ? "text" : "password";
      button.textContent = hidden ? "Hide" : "Show";    // the visible text is also the screen-reader name
      box.focus();
    });

    if (box.form) {                                      // hide it again before sending, so the browser
      box.form.addEventListener("submit", function () {  // never offers to remember it as plain text
        box.type = "password";
      });
    }
  });
});
