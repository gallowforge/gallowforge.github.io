// Copy the citation. If the clipboard is refused, it is selected, so that it can be copied by hand.
document.querySelectorAll('[data-cite]').forEach(function (b) {
  var box = document.getElementById(b.dataset.cite), say = b.parentNode.querySelector('[role=status]'), label = b.textContent, due;
  var tell = function (text, word) {
    clearTimeout(due); say.textContent = text; b.textContent = word;
    due = setTimeout(function () { say.textContent = ''; b.textContent = label; }, 4000);
  };
  b.addEventListener('click', function () {
    var pick = function () {
      var r = document.createRange(), s = getSelection(); r.selectNodeContents(box); s.removeAllRanges(); s.addRange(r);
      tell('It is selected. Copy it with your keyboard.', label);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(box.textContent).then(function () { tell('The citation is on your clipboard.', 'Copied'); }, pick);
    else pick();
  });
});
