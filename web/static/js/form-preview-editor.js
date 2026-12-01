(() => {
  const panel = document.getElementById('staff-form-editor');
  const toggle = document.getElementById('toggle-form-editor');
  if (!panel || !toggle) return;

  function setOpen(open) {
    panel.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    toggle.textContent = open ? 'Hide editor' : 'Edit form';
  }

  const studentForm = document.getElementById('student-form');
  const previewPage = document.getElementById('staff-preview-page');
  const pages = Array.from(studentForm.querySelectorAll('.intake-question-group'));
  const pageTitles = pages.map(page => page.querySelector('h2').textContent);
  const coursePage = Math.max(0, pageTitles.indexOf('Course request'));
  const supportingPage = pageTitles.indexOf('Supporting details');
  const additionalPage = pageTitles.indexOf('Additional information');
  const optionalPage = supportingPage === -1 ? coursePage : supportingPage;
  const extrasPage = additionalPage === -1 ? optionalPage : additionalPage;

  const heading = document.getElementById('staff-editor-title');
  const formDetails = panel.querySelector('[data-form-details]');
  const requestTypes = panel.querySelector('[data-request-types]');
  const detailsSection = formDetails.closest('section');
  const coreSection = panel.querySelector('[data-core-questions]');
  const coreQuestions = Array.from(coreSection.querySelectorAll('[data-core-question]'));
  const extrasSection = panel.querySelector('[data-additional-questions]');
  const empty = document.getElementById('staff-page-empty');
  const questionPage = question => {
    const index = pageTitles.indexOf(question.dataset.questionPage);
    return index === -1 ? optionalPage : index;
  };

  function syncEditorPage() {
    const page = Number(previewPage.value);
    heading.textContent = pageTitles[page] ? `Edit ${pageTitles[page]}` : 'Edit this page';
    formDetails.hidden = page !== 0;
    requestTypes.hidden = page !== coursePage;
    detailsSection.hidden = formDetails.hidden && requestTypes.hidden;
    for (const question of coreQuestions) question.hidden = questionPage(question) !== page;
    coreSection.hidden = coreQuestions.every(question => question.hidden);
    extrasSection.hidden = page !== extrasPage;
    empty.hidden = !(detailsSection.hidden && coreSection.hidden && extrasSection.hidden);
    panel.scrollTop = 0;
  }

  previewPage.addEventListener('change', syncEditorPage);
  const invalidQuestion = coreQuestions.find(question => question.querySelector('.errorlist'));
  const errorPage = formDetails.querySelector('.errorlist') ? 0
    : requestTypes.querySelector('.errorlist') ? coursePage
    : invalidQuestion ? questionPage(invalidQuestion)
    : extrasSection.querySelector('.errorlist') ? extrasPage
    : null;
  if (errorPage !== null && pages.length) {
    studentForm.dispatchEvent(new CustomEvent('staff-preview-select-page', {detail: errorPage}));
  }
  syncEditorPage();

  const title = panel.querySelector('[name="settings-form_title"]');
  const instructions = panel.querySelector('[name="settings-instructions"]');
  toggle.addEventListener('click', () => {
    const open = panel.hidden;
    setOpen(open);
    if (open) {
      heading.tabIndex = -1;
      heading.focus();
    }
  });
  title.addEventListener('input', () => {
    document.getElementById('title').textContent = title.value;
  });
  instructions.addEventListener('input', () => {
    const preview = document.getElementById('instructions');
    preview.textContent = instructions.value;
    preview.closest('details').hidden = !instructions.value.trim();
    if (instructions.value.trim()) preview.closest('details').open = true;
  });

  const idInput = document.getElementById('id_student_id');
  const minId = panel.querySelector('[name="question_student_id-id_min"]');
  const maxId = panel.querySelector('[name="question_student_id-id_max"]');
  if (idInput && minId && maxId) {
    const updateIdRange = () => {
      const valid = /^[0-9]{9}$/.test(minId.value) && /^[0-9]{9}$/.test(maxId.value)
        && minId.value <= maxId.value;
      idInput.placeholder = valid ? `Number must be between ${minId.value} and ${maxId.value}` : '';
    };
    minId.addEventListener('input', updateIdRange);
    maxId.addEventListener('input', updateIdRange);
  }

  for (const question of document.querySelectorAll('[data-preview-field]')) {
    const key = question.dataset.previewField;
    const editor = key.startsWith('answer_')
      ? Array.from(panel.querySelectorAll('[data-extra-question]')).find(
          row => row.querySelector('[name$="-question_id"]').value === key.slice(7)
        )
      : panel.querySelector(`[data-core-question="${CSS.escape(key)}"]`);
    if (!editor) continue;
    const wording = editor.querySelector('[name$="-label"]');
    const label = question.querySelector('.intake-label > label');
    if (!wording || !label) continue;

    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'staff-edit-question';
    button.textContent = 'Edit';
    const update = () => {
      label.textContent = wording.value;
      button.setAttribute('aria-label', `Edit question: ${wording.value}`);
    };
    button.setAttribute('aria-label', `Edit question: ${label.textContent}`);
    wording.addEventListener('input', update);
    button.addEventListener('click', () => {
      setOpen(true);
      if (editor.tagName === 'DETAILS') editor.open = true;
      wording.focus();
    });
    label.parentElement.append(button);
  }
})();
