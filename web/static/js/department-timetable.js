/* Read-only display of the imported schedule; exports use the original training schema. */
let reviewCapacityPinned = false;
const reviewCapacityPositions = new Map();
document.addEventListener('scroll', event => {
  if (!event.target.matches?.('.review-capacity-scroll')) return;
  const panel = event.target.closest('[data-review-capacity]');
  if (panel?.open) reviewCapacityPositions.set(panel.dataset.capacityCourse, event.target.scrollTop);
}, true);
document.addEventListener('toggle', event => {
  if (!event.target.matches?.('[data-review-capacity]')) return;
  reviewCapacityPinned = event.target.open;
  if (reviewCapacityPinned) {
    const panel = event.target;
    requestAnimationFrame(() => {
      panel.querySelector('.review-capacity-scroll').scrollTop =
        reviewCapacityPositions.get(panel.dataset.capacityCourse) || 0;
    });
  }
}, true);
document.addEventListener('htmx:beforeSwap', event => {
  if (event.detail.target?.id !== 'request-drawer-content') return;
  const panel = event.detail.target.querySelector('[data-review-capacity]');
  if (panel) reviewCapacityPinned = panel.open;
});
document.addEventListener('htmx:afterSwap', event => {
  if (event.detail.target?.id !== 'request-drawer-content') return;
  const panel = event.detail.target.querySelector('[data-review-capacity]');
  if (panel) panel.open = reviewCapacityPinned;
});

function renderDepartmentTimetable(target, selectedSection) {
  const data = document.getElementById(target.dataset.weeklyTimetable);
  if (!data || (selectedSection === undefined && target.hasChildNodes())) return;
  let sections = JSON.parse(data.textContent);
  const activeId = selectedSection ?? target.dataset.approvedSection ?? target.dataset.initialSection;
  const previews = document.getElementById(target.dataset.sectionPreviews);
  const selection = activeId && previews ? JSON.parse(previews.textContent)[activeId] : null;
  const sheet = target.closest('.request-review-sheet');
  sheet?.querySelectorAll('[data-capacity-section]').forEach(row => {
    row.classList.toggle('is-preview', row.dataset.capacitySection === String(activeId));
  });
  const checkData = sheet?.querySelector('#request-section-checks');
  const check = activeId && checkData ? JSON.parse(checkData.textContent)[activeId] : null;
  if (checkData) {
    sheet.querySelector('[data-review-section-title]').textContent = check?.title || 'Choose a section below';
    sheet.querySelector('[data-review-section-kind]').textContent = check?.confirmed
      ? 'Confirmed registration · no additional place used'
      : check?.agreed ? 'Agreed section · pending registration'
      : check?.suggested
      ? "Allocator's suggested section"
      : check?.requested ? 'Student-requested section'
      : check ? 'Alternative preview · model recommendation unchanged'
      : 'Current timetable and shared seat limits';
    const facts = sheet.querySelector('[data-review-section-facts]');
    facts.replaceChildren(...(check?.facts || []).map(text => {
      const item = document.createElement('li'); item.textContent = text; return item;
    }));
  }
  const alreadyRegistered = selection && sections.some(section => section.crn === selection.crn
    && (!section.requested || section.registered));
  const status = String(activeId) === target.dataset.approvedSection ? 'Approved'
    : selection?.requestedChoice ? 'Requested' : 'Selected';
  target.closest('.request-review-sheet')?.querySelectorAll('[data-requested-section]').forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.requestedSection === String(activeId)));
  });
  if (selection) {
    sections = sections.filter(section => !section.requested || section.registered);
    for (const section of sections) {
      delete section.requested;
      if (section.crn === selection.drop?.crn) section.previewLabel = 'Drop required';
    }
    const existing = sections.find(section => section.crn === selection.crn);
    if (existing) existing.previewLabel = status;
    else sections.push({...selection, previewLabel: status});
  }
  const key = target.parentElement.querySelector('[data-timetable-key]');
  if (key) {
    const requested = sections.find(section => section.requested);
    key.hidden = !selection && !requested;
    key.querySelector('[data-timetable-key-label]').textContent = selection
      ? `${status} section ${selection.section} · CRN ${selection.crn}` +
        (alreadyRegistered ? ' · Already in uploaded timetable' : '') +
        (selection.drop ? ` · Requires dropping ${selection.drop.course} (CRN ${selection.drop.crn})` : '')
      : requested?.registered ? 'Requested section · already on the timetable' : 'Requested section · preview';
    const missing = target.parentElement.querySelector('[data-request-time-missing]');
    if (missing) missing.hidden = Boolean(selection?.meetings.length);
    if (selection && !selection.meetings.length) {
      const message = missing || document.createElement('p');
      message.className = 'product-muted';
      message.dataset.requestTimeMissing = '';
      message.textContent = `No fixed meeting time is recorded for section ${selection.section} (CRN ${selection.crn}).`;
      message.hidden = false;
      if (!missing) target.before(message);
    }
  }
  target.replaceChildren();
  const element = (tag, cls, text) => {
    const node = document.createElement(tag);
    node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const clock = minute => `${String(Math.floor(minute / 60)).padStart(2, '0')}:${String(minute % 60).padStart(2, '0')}`;
  const meetings = sections.flatMap((section, color) => section.meetings.map(m => ({...m, section, color})));
  if (!meetings.length) {
    target.append(element('p', 'product-muted', 'No weekly meetings. Registered courses are listed below.'));
    return;
  }
  const start = Math.floor(Math.min(...meetings.map(m => m.start)) / 60) * 60;
  const end = Math.ceil(Math.max(...meetings.map(m => m.end)) / 60) * 60;
  const days = [['M', 'Mon'], ['T', 'Tue'], ['W', 'Wed'], ['R', 'Thu'], ['F', 'Fri']];
  if (meetings.some(m => m.days.includes('S'))) days.push(['S', 'Sat']);
  if (meetings.some(m => m.days.includes('U'))) days.push(['U', 'Sun']);
  const grid = element('div', 'schedule-week');
  const renderedBlocks = [];
  const axes = [];
  grid.style.setProperty('--schedule-days', days.length);
  grid.setAttribute('role', 'img');
  const highlighted = sections.find(section => section.previewLabel === status || section.requested);
  const preview = highlighted
    ? ` ${highlighted.previewLabel || "Requested"} section: ${highlighted.course}, section ${highlighted.section}, CRN ${highlighted.crn}. ` +
      highlighted.meetings.map(m => `${m.days} ${clock(m.start)}–${clock(m.end)}`).join('; ') + '.'
    : '';
  const condition = selection?.drop ? ` Requires dropping ${selection.drop.course}, CRN ${selection.drop.crn}.` : '';
  grid.setAttribute('aria-label', 'Weekly timetable.' + preview + condition);
  const hours = element('div', 'schedule-hours');
  hours.append(element('div', 'schedule-day-title', 'Time'));
  const axis = element('div', 'schedule-day');
  axis.style.height = `${end - start}px`;
  for (let minute = start; minute < end; minute += 60) {
    const tick = element('span', 'schedule-hour', clock(minute));
    tick.style.top = `${minute - start}px`;
    axes.push({tick, minute});
    axis.append(tick);
  }
  hours.append(axis);
  grid.append(hours);
  for (const [code, label] of days) {
    const column = element('div', '');
    column.append(element('div', 'schedule-day-title', label));
    const day = element('div', 'schedule-day');
    day.style.height = `${end - start}px`;
    const events = meetings.filter(m => m.days.includes(code)).sort((a, b) => a.start - b.start);
    const groups = [];
    for (const event of events) {
      let group = groups.at(-1);
      if (!group || event.start >= group.end) {
        group = {end: event.end, events: []};
        groups.push(group);
      }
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
      for (const event of group.events) {
        const label = event.section.previewLabel || (event.section.requested ? 'Requested' : '');
        const course = label ? `${label} · ${event.section.course}` : event.section.course;
        const block = element('div', label === 'Pending allocation'
          ? 'schedule-block schedule-block-pending'
          : label === 'Drop required' || label === 'Pending drop'
          ? 'schedule-block schedule-block-drop'
          : label ? 'schedule-block schedule-block-requested'
          : `schedule-block schedule-color-${event.color % 5}`);
        if (label) {
          block.title = `${course} · Section ${event.section.section} · CRN ${event.section.crn} · ${clock(event.start)}–${clock(event.end)}`;
        }
        block.style.top = `${event.start - start}px`;
        block.style.height = `${event.end - event.start}px`;
        block.style.left = `${event.lane * 100 / lanes.length}%`;
        block.style.width = `${100 / lanes.length}%`;
        block.append(element('strong', '', course),
          element('span', '', `Sec ${event.section.section} · ${event.section.crn}`),
          element('small', '', `${clock(event.start)}–${clock(event.end)}`));
        renderedBlocks.push({block, start: event.start, end: event.end});
        day.append(block);
      }
    }
    column.append(day);
    grid.append(column);
  }
  target.append(grid);
  function fitMeetingContent() {
    if (!target.getBoundingClientRect().width) return;
    // Use one scale for the whole week so larger labels never distort meeting
    // durations or create overlaps with the next class.
    for (const {block} of renderedBlocks) block.style.height = 'auto';
    const scale = Math.max(1, ...renderedBlocks.map(({block, start, end}) =>
      (Math.ceil(block.getBoundingClientRect().height) + 2) / (end - start)));
    grid.style.setProperty('--schedule-hour-height', `${60 * scale}px`);
    grid.querySelectorAll('.schedule-day').forEach(day => {
      day.style.height = `${(end - start) * scale}px`;
    });
    for (const {tick, minute} of axes) tick.style.top = `${(minute - start) * scale}px`;
    for (const event of renderedBlocks) {
      event.block.style.top = `${(event.start - start) * scale}px`;
      event.block.style.height = `${(event.end - event.start) * scale}px`;
    }
  }
  target.fitMeetingContent = fitMeetingContent;
  fitMeetingContent();
  requestAnimationFrame(fitMeetingContent);
  if (!target.meetingResizeObserver) {
    let lastWidth = 0;
    target.meetingResizeObserver = new ResizeObserver(entries => {
      const width = entries[0].contentRect.width;
      if (width !== lastWidth) {
        lastWidth = width;
        target.fitMeetingContent?.();
      }
    });
    target.meetingResizeObserver.observe(target);
  }
  const requestedBlock = grid.querySelector('.schedule-block-requested');
  if (requestedBlock && target.clientWidth < grid.scrollWidth) {
    const viewport = target.getBoundingClientRect();
    const block = requestedBlock.getBoundingClientRect();
    if (block.right > viewport.right) target.scrollLeft += block.left - viewport.left;
  }
}

function renderDepartmentTimetables(root) {
  root.querySelectorAll('[data-weekly-timetable]').forEach(target => renderDepartmentTimetable(target));
}

renderDepartmentTimetables(document);
document.addEventListener('htmx:afterSwap', event => renderDepartmentTimetables(event.detail.target));
document.addEventListener('htmx:beforeCleanupElement', event => {
  event.detail.elt.meetingResizeObserver?.disconnect();
});

document.addEventListener('click', event => {
  const button = event.target.closest('[data-requested-section]');
  if (!button) return;
  const timetable = button.closest('.request-review-sheet')?.querySelector('[data-section-previews]');
  if (timetable) renderDepartmentTimetable(timetable, button.dataset.requestedSection);
});

document.addEventListener('change', event => {
  if (!event.target.matches('[data-timetable-section]')) return;
  const option = event.target.selectedOptions[0];
  const agree = event.target.form.querySelector('button[value="agree"]');
  if (agree) agree.disabled = !event.target.value;
  const seatNote = event.target.closest('.request-demo-review')?.querySelector('[data-decision-seat-note]');
  if (seatNote) seatNote.textContent = option?.dataset.alreadyRegistered
    ? 'Agree confirms this request without using another place.'
    : event.target.value ? 'Agree reserves one place; registration is unchanged.'
    : 'Choose a section before agreeing.';
  const confirmation = event.target.form.querySelector('[data-drop-confirmation]');
  if (confirmation) {
    confirmation.replaceChildren();
    const crn = option?.dataset.dropCrn;
    if (crn) {
      const label = document.createElement('label');
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.name = 'drop_crn';
      box.value = crn;
      box.required = true;
      label.append(box, `I confirmed the student can drop ${option.dataset.dropCourse} (CRN ${crn}).`);
      confirmation.append(label);
    }
  }
  const timetable = event.target.closest('.request-review-sheet')
    ?.querySelector('[data-section-previews]');
  if (timetable) renderDepartmentTimetable(timetable, event.target.value);
});
