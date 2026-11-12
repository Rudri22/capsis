/* Keep answers in one form while showing one questionnaire section at a time. */
(() => {
  document.querySelectorAll('.student-intake form').forEach(form => {
    const steps = Array.from(form.querySelectorAll('.intake-question-group'));
    const finalActions = form.querySelector('[data-intake-submit]');
    if (!steps.length || !finalActions) return;
    form.classList.add('intake-paged');
    form.noValidate = true;
    const progress = document.createElement('p');
    progress.className = 'intake-step-progress';
    progress.setAttribute('role', 'status');
    form.prepend(progress);
    const navigation = document.createElement('div');
    navigation.className = 'intake-step-navigation';
    const back = document.createElement('button');
    back.type = 'button'; back.className = 'btn btn-outline-primary'; back.textContent = 'Back';
    const next = document.createElement('button');
    next.type = 'button'; next.className = 'btn btn-primary'; next.textContent = 'Next';
    const hint = document.createElement('span');
    hint.className = 'intake-help'; hint.textContent = 'Complete required fields to continue.';
    navigation.append(back, hint, next);
    finalActions.before(navigation);
    let current = 0;
    const fields = step => Array.from(step.querySelectorAll('input, select, textarea'))
      .filter(control => !control.closest('.intake-question')?.hidden);
    const invalid = step => fields(step).find(control => control.willValidate && !control.validity.valid);
    const review = steps.find(step => step.querySelector('h2')?.textContent === 'Review');
    const summary = document.createElement('div');
    summary.className = 'intake-review';
    review?.querySelector('h2').after(summary);
    function summarize() {
      summary.replaceChildren();
      for (const step of steps) {
        if (step === review) continue;
        const heading = document.createElement('h3');
        heading.textContent = step.querySelector('h2').textContent;
        const list = document.createElement('dl');
        for (const question of step.querySelectorAll('.intake-question')) {
          if (question.hidden) continue;
          const controls = Array.from(question.querySelectorAll('input, select, textarea')).filter(c => c.name);
          const values = controls.flatMap(c => {
            if (c.tagName === 'SELECT') return Array.from(c.selectedOptions).filter(o => o.value).map(o => o.textContent);
            if (c.type === 'checkbox' || c.type === 'radio') return c.checked ? [c.closest('label')?.textContent.trim() || 'Yes'] : [];
            return c.value.trim() ? [c.value] : [];
          });
          if (!values.length) continue;
          const term = document.createElement('dt');
          term.textContent = question.querySelector('.intake-label label, legend, label')?.textContent.trim() || 'Answer';
          const answer = document.createElement('dd');
          answer.textContent = values.join('; ') || 'Not provided';
          list.append(term, answer);
        }
        summary.append(heading, list);
      }
    }
    function updateButtons() {
      const incomplete = Boolean(invalid(steps[current]));
      next.disabled = incomplete;
      hint.hidden = !incomplete || current === steps.length - 1;
    }
    function show(index, focus = true) {
      current = index;
      steps.forEach((step, i) => { step.hidden = i !== index; });
      if (focus) {
        steps[index].classList.remove('intake-step-enter');
        void steps[index].offsetWidth;
        steps[index].classList.add('intake-step-enter');
      }
      progress.textContent = `Step ${index + 1} of ${steps.length}`;
      back.hidden = index === 0;
      next.hidden = index === steps.length - 1;
      finalActions.hidden = index !== steps.length - 1;
      if (steps[index] === review) summarize();
      updateButtons();
      if (focus) {
        const heading = steps[index].querySelector('h2');
        heading.tabIndex = -1;
        heading.focus({preventScroll: true});
        progress.scrollIntoView({block: 'start'});
      }
    }
    function advance() {
      const control = invalid(steps[current]);
      if (control) { control.reportValidity(); return; }
      if (current < steps.length - 1) show(current + 1);
    }
    back.addEventListener('click', () => show(current - 1));
    next.addEventListener('click', advance);
    form.addEventListener('input', updateButtons);
    form.addEventListener('change', updateButtons);
    form.addEventListener('submit', event => {
      if (current < steps.length - 1) { event.preventDefault(); advance(); return; }
      const index = steps.findIndex(step => invalid(step));
      if (index !== -1) {
        event.preventDefault(); show(index); invalid(steps[index]).reportValidity();
      }
    });
    // Bring server-side validation errors into view without discarding any answers.
    const errorStep = steps.findIndex(step => step.querySelector('.errorlist'));
    show(errorStep === -1 ? 0 : errorStep, false);
  });
})();
