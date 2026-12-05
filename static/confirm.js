/*
confirm.js - asks "Are you sure?" before an action that cannot be undone.
Any form with a data-confirm="..." attribute shows that question first; Cancel stops the form.
A separate file, never inline JavaScript, so the Content Security Policy still blocks injected
scripts. Without JavaScript the form still works (the server checks everything anyway).
*/
document.addEventListener("submit", function (event) {
  var question = event.target.getAttribute("data-confirm");
  if (question && !window.confirm(question)) {
    event.preventDefault();                              // Cancel: nothing is sent
  }
});
