/* Keep native required-field validation and the no-JavaScript form fallback. */
(() => {
  const semester = document.getElementById('semester');
  if (!semester) return;
  const button = semester.form.querySelector('button[type="submit"]');
  const update = () => { button.disabled = semester.disabled || !semester.value; };
  semester.addEventListener('input', update);
  semester.addEventListener('change', update);
  window.addEventListener('pageshow', update);
  update();
})();
