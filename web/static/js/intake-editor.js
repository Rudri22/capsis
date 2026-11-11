(() => {
  const container = document.getElementById('extra-questions');
  const total = document.getElementById('id_extra-TOTAL_FORMS');
  const template = document.getElementById('extra-question-template');
  const button = document.getElementById('add-question');
  if (!container || !total || !template || !button) return;
  function configure(row) {
    const remove = row.querySelector('[name$="-DELETE"]');
    if (remove) {
      const updateRemoved = () => {
        row.querySelectorAll('input, select, textarea').forEach(control => {
          if (control !== remove && control.type !== 'hidden') control.disabled = remove.checked;
        });
        row.classList.toggle('is-removed', remove.checked);
      };
      remove.addEventListener('change', updateRemoved);
      updateRemoved();
    }
    const kind = row.querySelector('select[name$="-kind"]');
    const options = row.querySelector('[data-extra-options]');
    if (kind && options) {
      const update = () => { options.hidden = !['single_choice', 'multiple_choice'].includes(kind.value); };
      kind.addEventListener('change', update);
      update();
    }
  }
  container.querySelectorAll('[data-extra-question]').forEach(configure);
  document.querySelectorAll('.question-editor').forEach(row => {
    if (row.querySelector('.errorlist')) row.open = true;
  });
  button.addEventListener('click', () => {
    const rows = Array.from(container.querySelectorAll('[data-extra-question]'));
    const active = rows.filter(row => !row.querySelector('[name$="-DELETE"]')?.checked).length;
    const message = document.getElementById('question-limit');
    if (active >= 10 || Number(total.value) >= 20) {
      message.textContent = active >= 10 ? 'You can include up to 10 additional questions.' : 'Save removed questions before adding more.';
      return;
    }
    message.textContent = '';
    const index = Number(total.value);
    const fragment = template.content.cloneNode(true);
    const holder = document.createElement('div');
    holder.append(fragment);
    holder.innerHTML = holder.innerHTML.replaceAll('__prefix__', String(index));
    const row = holder.firstElementChild;
    container.append(row);
    total.value = index + 1;
    configure(row);
    row.querySelector('input:not([type="hidden"])')?.focus();
  });
})();
