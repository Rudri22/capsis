/* Read-only display of the imported schedule; exports use the original training schema. */
(() => {
  const data = document.getElementById('department-timetable-data');
  const target = document.getElementById('department-timetable');
  if (!data || !target) return;
  const sections = JSON.parse(data.textContent);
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
  grid.style.setProperty('--schedule-days', days.length);
  grid.setAttribute('role', 'img');
  grid.setAttribute('aria-label', 'Weekly timetable; all course and meeting details are listed in the table below.');
  const hours = element('div', 'schedule-hours');
  hours.append(element('div', 'schedule-day-title', 'Time'));
  const axis = element('div', 'schedule-day');
  axis.style.height = `${end - start}px`;
  for (let minute = start; minute < end; minute += 60) {
    const tick = element('span', 'schedule-hour', clock(minute));
    tick.style.top = `${minute - start}px`;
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
        const block = element('div', `schedule-block schedule-color-${event.color % 5}`);
        block.style.top = `${event.start - start}px`;
        block.style.height = `${event.end - event.start}px`;
        block.style.left = `${event.lane * 100 / lanes.length}%`;
        block.style.width = `${100 / lanes.length}%`;
        block.append(element('strong', '', event.section.course),
          element('span', '', `Sec ${event.section.section} · ${event.section.crn}`),
          element('small', '', `${clock(event.start)}–${clock(event.end)}`));
        day.append(block);
      }
    }
    column.append(day);
    grid.append(column);
  }
  target.append(grid);
})();
