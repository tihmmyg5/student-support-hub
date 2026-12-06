/*
copy.js - a "Copy" button for text that is shown only once (the adviser's temporary password, the 2-step setup key).
Separate file, never inline JavaScript, so the Content Security Policy still blocks injected scripts.
The text is copied straight from the page; it is never sent anywhere or stored by the app.
*/
document.addEventListener("click", function (event) {
  var button = event.target.closest("[data-copy-target]");
  if (!button) {
    return;
  }
  var text = document.getElementById(button.getAttribute("data-copy-target")).textContent;
  navigator.clipboard.writeText(text).then(function () {
    button.textContent = "Copied";                       // the visible text is also the screen-reader name
    setTimeout(function () { button.textContent = "Copy"; }, 2000);
  }, function () {
    button.textContent = "Select and copy it by hand";   // clipboard blocked by the browser
  });
});
