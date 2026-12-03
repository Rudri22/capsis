(() => {
  const preview = Boolean(document.querySelector('[data-form-preview]'));
  if (preview && !document.getElementById('id_preferred_sections')) return;
  const studentId = document.getElementById('id_student_id');
  function validateStudentId() {
    const position = studentId.selectionStart;
    const before = studentId.value.slice(0, position).replace(/[^0-9]/g, '').length;
    const digits = studentId.value.replace(/[^0-9]/g, '');
    if (studentId.value !== digits) {
      studentId.value = digits;
      studentId.setSelectionRange(before, before);
    }
    const lower = Number(studentId.dataset.idMin), upper = Number(studentId.dataset.idMax);
    studentId.setCustomValidity(digits && digits.length !== 9 ? 'Enter exactly 9 digits.'
      : digits && lower && upper && (Number(digits) < lower || Number(digits) > upper)
        ? `ID must be between ${lower} and ${upper}.` : '');
  }
  studentId?.addEventListener('input', validateStudentId);
  if (studentId) validateStudentId();
  const course = document.getElementById('id_course');
  const data = document.getElementById('section-options');
  const inventory = data ? JSON.parse(data.textContent) : [];
  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  };
  const normalize = text => text.toLowerCase().replace(/\s+/g, '');
  if (course && !preview) {
    const search = element('input');
    search.id = course.id + '_search';
    search.type = 'text';
    search.placeholder = 'Search for a course, e.g. EECE 310';
    search.autocomplete = 'off';
    search.required = course.required;
    search.setAttribute('role', 'combobox');
    search.setAttribute('aria-autocomplete', 'list');
    search.setAttribute('aria-expanded', 'false');
    search.setAttribute('aria-controls', 'request-course-options');
    const wrapper = element('div', 'course-search');
    const list = element('div', 'course-search-options');
    list.id = 'request-course-options';
    list.setAttribute('role', 'listbox');
    list.hidden = true;
    const options = Array.from(course.options).filter(o => o.value).map(o => ({
      value: o.value, text: o.text,
      title: inventory.find(s => String(s.course) === o.value)?.title || '',
    }));
    let matches = [], active = -1;
    search.value = options.find(o => o.value === course.value)?.text || '';
    for (const attr of ['aria-describedby', 'aria-invalid']) {
      if (course.hasAttribute(attr)) search.setAttribute(attr, course.getAttribute(attr));
    }
    wrapper.append(search, list);
    course.before(wrapper);
    document.querySelector(`label[for="${course.id}"]`)?.setAttribute('for', search.id);
    course.hidden = true;
    course.required = false;
    function close() {
      list.hidden = true;
      search.setAttribute('aria-expanded', 'false');
      search.removeAttribute('aria-activedescendant');
      active = -1;
    }
    function select(option) {
      search.value = option.text;
      course.value = option.value;
      search.setCustomValidity('');
      close();
      course.dispatchEvent(new Event('change', {bubbles: true}));
    }
    function highlight(index) {
      active = index;
      const items = Array.from(list.querySelectorAll('[role="option"]'));
      items.forEach((item, i) => item.setAttribute('aria-selected', String(i === index)));
      if (items[index]) {
        search.setAttribute('aria-activedescendant', items[index].id);
        items[index].scrollIntoView({block: 'nearest'});
      }
    }
    function render() {
      const query = normalize(search.value);
      matches = options.filter(o => normalize(`${o.text} ${o.title}`).includes(query));
      list.replaceChildren();
      active = -1;
      search.removeAttribute('aria-activedescendant');
      matches.forEach((option, i) => {
        const item = element('div', 'course-search-option');
        item.id = `request-course-option-${i}`;
        item.setAttribute('role', 'option');
        item.setAttribute('aria-selected', 'false');
        item.append(element('strong', '', option.text));
        if (option.title) item.append(element('span', '', option.title));
        item.addEventListener('mousedown', event => event.preventDefault());
        item.addEventListener('click', () => select(option));
        list.append(item);
      });
      if (!matches.length) list.append(element('p', 'course-search-empty', 'No matching courses in this semester.'));
      list.hidden = false;
      search.setAttribute('aria-expanded', 'true');
    }
    search.addEventListener('input', () => {
      const match = options.find(o => normalize(o.text) === normalize(search.value));
      course.value = match?.value || '';
      search.setCustomValidity(search.value && !match ? 'Select a matching course from the list.' : '');
      course.dispatchEvent(new Event('change', {bubbles: true}));
      render();
    });
    search.addEventListener('focus', render);
    search.addEventListener('blur', close);
    search.addEventListener('keydown', event => {
      if (event.key === 'Escape') { event.preventDefault(); close(); }
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        if (list.hidden) render();
        if (matches.length) highlight((active + (event.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length);
      }
      if (event.key === 'Enter' && !list.hidden && matches.length) {
        event.preventDefault(); select(matches[active < 0 ? 0 : active]);
      }
    });
  }
  const scheduleField = document.getElementById('id_current_schedule');
  if (!preview && scheduleField && typeof HTMLDialogElement !== 'undefined') {
    const selectedIds = () => new Set(Array.from(scheduleField.selectedOptions).map(o => o.value));
    const summary = element('p', 'intake-help');
    const open = element('button', 'btn btn-outline-primary', 'Edit my schedule');
    open.type = 'button';
    open.setAttribute('aria-haspopup', 'dialog');
    scheduleField.before(open, summary);
    scheduleField.hidden = true;
    scheduleField.required = false;
    const refreshSummary = () => {
      const selected = inventory.filter(s => selectedIds().has(String(s.id)));
      summary.textContent = selected.length
        ? selected.map(s => `${s.code} · Section ${s.number}`).join(' / ')
        : 'No courses added yet. Add the sections you are currently registered in.';
    };
    const dialog = element('dialog', 'schedule-editor');
    dialog.setAttribute('aria-labelledby', 'schedule-editor-title');
    const header = element('div', 'schedule-editor-header');
    const title = element('h2', '', 'My current schedule');
    title.id = 'schedule-editor-title';
    const cancel = element('button', 'btn btn-outline-primary', 'Cancel');
    cancel.type = 'button';
    cancel.addEventListener('click', () => dialog.close());
    header.append(title, cancel);
    const body = element('div', 'schedule-editor-body');
    const sidebar = element('div', 'schedule-editor-sidebar');
    const label = element('label', '', 'Enter a CRN or find a course');
    label.htmlFor = 'schedule-course-search';
    const search = element('input');
    search.id = label.htmlFor;
    search.type = 'search';
    search.placeholder = 'CRN, course code or title';
    const results = element('div', 'schedule-search-results');
    const count = element('p', 'intake-help');
    count.setAttribute('role', 'status');
    const selectedList = element('div', 'schedule-selected');
    sidebar.append(label, search, count, results, element('h3', '', 'Added sections'), selectedList);
    const timetable = element('div', 'schedule-timetable');
    body.append(sidebar, timetable);
    const footer = element('div', 'schedule-editor-footer');
    const note = element('p', 'intake-help', 'Add only your current registrations, not the section you are requesting.');
    const save = element('button', 'btn btn-primary', 'Use this schedule');
    save.type = 'button';
    footer.append(note, save);
    dialog.append(header, body, footer);
    document.body.append(dialog);
    let draft = new Set();
    const time = n => `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`;
    const usable = m => Number.isInteger(m.start) && Number.isInteger(m.end) && m.end > m.start && /[MTWRFSU]/.test(m.days);
    function renderResults() {
      results.replaceChildren();
      const query = normalize(search.value);
      const matches = query ? inventory.filter(s => normalize(`${s.code} ${s.title} ${s.crn}`).includes(query)) : [];
      count.textContent = query ? `${matches.length} matching sections` : 'Search to see this semester’s sections.';
      for (const section of matches) {
        const row = element('div', 'schedule-result');
        row.append(element('strong', '', `${section.code} · Section ${section.number}`),
          element('small', '', section.label.split(' · ').slice(2).join(' · ')));
        const add = element('button', 'btn btn-outline-primary btn-sm', draft.has(String(section.id)) ? 'Added' : 'Add');
        add.type = 'button';
        add.disabled = draft.has(String(section.id));
        add.setAttribute('aria-label', `Add ${section.code} section ${section.number}, CRN ${section.crn}`);
        add.addEventListener('click', () => { draft.add(String(section.id)); render(); });
        row.append(add);
        results.append(row);
      }
    }
    function render() {
      renderResults();
      selectedList.replaceChildren();
      timetable.replaceChildren();
      const selected = inventory.filter(s => draft.has(String(s.id)));
      if (!selected.length) selectedList.append(element('p', 'intake-help', 'Your schedule is empty.'));
      for (const section of selected) {
        const row = element('div', 'schedule-result');
        row.append(element('span', '', `${section.code} · Section ${section.number}`));
        const remove = element('button', 'btn btn-outline-primary btn-sm', 'Remove');
        remove.type = 'button';
        remove.setAttribute('aria-label', `Remove ${section.code} section ${section.number}`);
        remove.addEventListener('click', () => { draft.delete(String(section.id)); render(); });
        row.append(remove);
        selectedList.append(row);
      }
      const meetings = selected.flatMap((s, color) => s.meetings.filter(usable).map(m => ({...m, section: s, color})));
      const start = Math.floor(Math.min(480, ...meetings.map(m => m.start)) / 60) * 60;
      const end = Math.ceil(Math.max(1080, ...meetings.map(m => m.end)) / 60) * 60;
      const days = [['M', 'Mon'], ['T', 'Tue'], ['W', 'Wed'], ['R', 'Thu'], ['F', 'Fri'], ['S', 'Sat']];
      if (meetings.some(m => m.days.includes('U'))) days.push(['U', 'Sun']);
      const grid = element('div', 'schedule-week');
      grid.style.setProperty('--schedule-days', days.length);
      grid.setAttribute('aria-label', 'Weekly schedule');
      const hours = element('div', 'schedule-hours');
      hours.append(element('div', 'schedule-day-title', 'Time'));
      const axis = element('div', 'schedule-day');
      axis.style.height = `${end - start}px`;
      for (let minute = start; minute < end; minute += 60) {
        const tick = element('span', 'schedule-hour', time(minute));
        tick.style.top = `${minute - start}px`;
        axis.append(tick);
      }
      hours.append(axis);
      grid.append(hours);
      let hasConflict = false;
      for (const [code, name] of days) {
        const column = element('div');
        column.append(element('div', 'schedule-day-title', name));
        const day = element('div', 'schedule-day');
        day.style.height = `${end - start}px`;
        const events = meetings.filter(m => m.days.includes(code)).sort((a, b) => a.start - b.start);
        // Lay overlapping meetings side by side; never hide one behind another.
        const groups = [];
        for (const event of events) {
          let group = groups.at(-1);
          if (!group || event.start >= group.end) { group = {end: event.end, events: []}; groups.push(group); }
          group.end = Math.max(group.end, event.end);
          group.events.push(event);
        }
        for (const group of groups) {
          const lanes = [];
          for (const event of group.events) {
            let lane = lanes.findIndex(end => end <= event.start);
            if (lane < 0) lane = lanes.length;
            lanes[lane] = event.end;
            event.lane = lane;
          }
          if (lanes.length > 1) hasConflict = true;
          for (const event of group.events) {
            const block = element('div', `schedule-block schedule-color-${event.color % 5}`);
            block.style.top = `${event.start - start}px`;
            block.style.height = `${event.end - event.start}px`;
            block.style.left = `${event.lane * 100 / lanes.length}%`;
            block.style.width = `${100 / lanes.length}%`;
            block.title = `${event.section.label}${event.section.room ? ' · ' + event.section.room : ''}`;
            block.append(element('strong', '', event.section.code), element('span', '', `Sec ${event.section.number}`), element('small', '', `${time(event.start)}–${time(event.end)}`));
            day.append(block);
          }
        }
        column.append(day);
        grid.append(column);
      }
      if (hasConflict) timetable.append(element('p', 'schedule-warning', 'Some meeting times overlap. Check that you chose your current sections.'));
      const unknown = selected.filter(s => !s.meetings.length || s.meetings.some(m => !usable(m)));
      if (unknown.length) timetable.append(element('p', 'schedule-warning', `Meeting times not available for: ${unknown.map(s => `${s.code} section ${s.number}`).join(', ')}. These sections are still included.`));
      timetable.append(grid);
    }
    search.addEventListener('input', renderResults);
    open.addEventListener('click', () => { draft = selectedIds(); search.value = ''; render(); dialog.showModal(); search.focus(); });
    save.addEventListener('click', () => {
      Array.from(scheduleField.options).forEach(o => { o.selected = draft.has(o.value); });
      scheduleField.dispatchEvent(new Event('change', {bubbles: true}));
      refreshSummary();
      dialog.close();
    });
    dialog.addEventListener('close', () => open.focus());
    scheduleField.addEventListener('change', refreshSummary);
    refreshSummary();
  }
  const sections = ['requested_section', 'preferred_sections', 'current_section', 'alternative_sections']
    .map(key => document.getElementById('id_' + key)).filter(Boolean);
  if (!course || !data) return;
  const courses = new Map(inventory.map(s => [String(s.id), String(s.course)]));
  const originals = new Map(sections.map(section => [section,
    Array.from(section.options).map(o => o.cloneNode(true))]));
  function update(courseId = course.value) {
    for (const section of sections) {
      const selected = new Set(Array.from(section.selectedOptions).map(o => o.value));
      section.replaceChildren(...originals.get(section).filter(o => !o.value || courses.get(o.value) === courseId).map(o => o.cloneNode(true)));
      Array.from(section.options).forEach(o => { o.selected = selected.has(o.value); });
    }
  }
  const purpose = document.getElementById('id_request_purpose');
  const current = document.getElementById('id_current_section');
  const requested = document.getElementById('id_requested_section');
  const anySection = document.getElementById('id_any_section');
  const preferred = document.getElementById('id_preferred_sections');
  const petition = document.getElementById('id_has_petition');
  const petitionNumber = document.getElementById('id_petition_number');
  const checklist = preferred && document.createElement('div');
  if (checklist) {
    const label = document.querySelector('label[for="id_preferred_sections"]');
    checklist.className = 'intake-radio-options intake-crn-checklist';
    checklist.setAttribute('role', 'group');
    if (label) {
      label.id = 'preferred-crns-label';
      label.removeAttribute('for');
      checklist.setAttribute('aria-labelledby', label.id);
    }
    preferred.hidden = true;
    preferred.after(checklist);
  }
  function validatePreferred() {
    const first = checklist?.querySelector('input');
    first?.setCustomValidity(
      anySection?.value === 'no' && !preferred.selectedOptions.length
        ? 'Choose at least one preferred CRN.' : ''
    );
  }
  function renderPreferred() {
    if (!checklist) return;
    checklist.replaceChildren();
    for (const option of preferred.options) {
      if (!option.value) continue;
      const label = document.createElement('label');
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.checked = option.selected;
      checkbox.disabled = preview || preferred.disabled;
      checkbox.addEventListener('change', () => {
        option.selected = checkbox.checked;
        validatePreferred();
        preferred.dispatchEvent(new Event('change', {bubbles: true}));
      });
      const section = inventory.find(section => String(section.id) === option.value);
      const text = section ? `Section ${section.number} · CRN ${section.crn}` : option.textContent;
      label.append(checkbox, text);
      checklist.append(label);
    }
    if (!checklist.children.length) {
      checklist.textContent = course.value ? 'No sections are listed.' : 'Choose a course to see its sections.';
    }
    validatePreferred();
  }
  if (preview) {
    const sample = inventory[0];
    if (sample) {
      checklist.before(element('p', 'intake-help', `Example sections for ${sample.code}`));
      update(String(sample.course));
    }
    renderPreferred();
    return;
  }
  const scheduleStatus = document.getElementById('id_schedule_status');
  const schedule = document.getElementById('id_current_schedule');
  function conditional() {
    if (anySection && requested) {
      const acceptsAny = anySection.value === 'yes';
      requested.required = anySection.value === 'no';
      requested.closest('.intake-question').hidden = acceptsAny;
      if (acceptsAny) requested.value = '';
    }
    if (preferred) {
      const chooseSections = anySection?.value === 'no';
      preferred.closest('.intake-question').hidden = !chooseSections;
      if (!chooseSections) preferred.selectedIndex = -1;
      renderPreferred();
    }
    if (petition && petitionNumber) {
      const hasPetition = petition.type === 'checkbox' ? petition.checked
        : ['on', 'true', '1', 'yes'].includes(petition.value.toLowerCase());
      petitionNumber.closest('.intake-question').hidden = !hasPetition;
      petitionNumber.required = hasPetition;
      if (!hasPetition) petitionNumber.value = '';
    }
    if (purpose && current) {
      const changingSection = purpose.value === 'section_change';
      current.required = changingSection;
      current.closest('.intake-question').hidden = !changingSection;
      if (!changingSection) current.value = '';
    }
    if (scheduleStatus && schedule) {
      schedule.closest('.intake-question').hidden = scheduleStatus.value !== 'listed';
      // A student may have only non-EECE registrations, listed in the text field.
      schedule.required = false;
      if (scheduleStatus.value === 'empty') {
        Array.from(schedule.options).forEach(o => { o.selected = false; });
        schedule.dispatchEvent(new Event('change', {bubbles: true}));
      }
    }
  }
  course.addEventListener('change', () => {
    update();
    conditional();
  });
  update();
  petition?.addEventListener('change', conditional);
  purpose?.addEventListener('change', conditional);
  anySection?.addEventListener('change', conditional);
  scheduleStatus?.addEventListener('change', conditional);
  conditional();
})();
