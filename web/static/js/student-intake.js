(() => {
  document.querySelectorAll('[data-form-preview]').forEach(form => {
    form.addEventListener('submit', event => event.preventDefault());
  });
  const course = document.getElementById('id_course');
  const sections = ['requested_section', 'current_section', 'alternative_sections']
    .map(key => document.getElementById('id_' + key)).filter(Boolean);
  const data = document.getElementById('section-options');
  if (!course || !sections.length || !data) return;
  const courses = new Map(JSON.parse(data.textContent).map(s => [String(s.id), String(s.course)]));
  const originals = new Map(sections.map(section => [section,
    Array.from(section.options).map(o => o.cloneNode(true))]));
  function update() {
    for (const section of sections) {
      const selected = new Set(Array.from(section.selectedOptions).map(o => o.value));
      section.replaceChildren(...originals.get(section).filter(o => !o.value || courses.get(o.value) === course.value).map(o => o.cloneNode(true)));
      Array.from(section.options).forEach(o => { o.selected = selected.has(o.value); });
    }
  }
  course.addEventListener('change', update);
  update();
  const purpose = document.getElementById('id_request_purpose');
  const current = document.getElementById('id_current_section');
  const scheduleStatus = document.getElementById('id_schedule_status');
  const schedule = document.getElementById('id_current_schedule');
  function conditional() {
    if (purpose && current) current.required = purpose.value === 'section_change';
    if (scheduleStatus && schedule) {
      schedule.closest('.intake-question').hidden = scheduleStatus.value !== 'listed';
      // A student may have only non-EECE registrations, listed in the text field.
      schedule.required = false;
      if (scheduleStatus.value === 'empty') Array.from(schedule.options).forEach(o => { o.selected = false; });
    }
  }
  purpose?.addEventListener('change', conditional);
  scheduleStatus?.addEventListener('change', conditional);
  conditional();
})();
