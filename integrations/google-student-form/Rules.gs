// Pure validation shared by the Google service and local contract tests.
function validateStudentAnswers_(config, submitted) {
  if (!submitted || typeof submitted !== 'object' || Array.isArray(submitted)) throw new Error('Check your answers.');
  const fields = new Map(config.fields.map(f => [f.name, f]));
  if (Object.keys(submitted).some(k => !fields.has(k))) throw new Error('Reload the form before submitting.');
  const answers = {};
  for (const field of config.fields) {
    let value = submitted[field.name] ?? (field.multiple ? [] : '');
    if (field.multiple) {
      if (!Array.isArray(value) || value.length > 100) throw new Error('Check your selected sections.');
      value = [...new Set(value.map(String))];
    } else {
      if (typeof value !== 'string' || value.length > (field.max_length || 2000)) throw new Error('Check ' + field.label + '.');
      value = value.trim();
    }
    if (field.required && !value.length) throw new Error('Complete ' + field.label + '.');
    const choices = field.name === 'current_schedule' ? config.sections.map(s => String(s.id)) : (field.choices || []).map(c => String(c[0]));
    if (choices.length && (field.multiple ? value : value ? [value] : []).some(v => !choices.includes(v))) throw new Error('Choose a listed answer for ' + field.label + '.');
    answers[field.name] = value;
  }
  if (!/^[0-9]{9}$/.test(answers.student_id || '')) throw new Error('Student ID must contain exactly 9 digits.');
  const range = config.schema && config.schema.student_id_range;
  if (range && (Number(answers.student_id) < range[0] || Number(answers.student_id) > range[1])) throw new Error('ID must be between ' + range[0] + ' and ' + range[1] + '.');
  if (answers.mobile_number && (!/^\+?[0-9 ()\-\.]+$/.test(answers.mobile_number) || !/^[0-9]{7,15}$/.test(answers.mobile_number.replace(/[^0-9]/g,'')))) throw new Error('Enter a valid mobile number, including country code.');
  const byId = new Map(config.sections.map(s => [String(s.id), s]));
  const preferred = answers.preferred_sections || (answers.requested_section ? [answers.requested_section] : []);
  const current = byId.get(answers.current_section);
  if (answers.any_section === 'yes' && preferred.length) throw new Error('Choose a preferred CRN or accept any section.');
  if (answers.any_section === 'no' && !preferred.length) throw new Error('Choose the CRN of the section you prefer.');
  if (preferred.some(id => String(byId.get(id)?.course) !== answers.course)) throw new Error('Choose a section of the requested course.');
  if (answers.request_purpose === 'section_change') {
    if (!current || String(current.course) !== answers.course) throw new Error('Choose the section you currently hold.');
    if (preferred.includes(answers.current_section)) throw new Error('Choose a different preferred section.');
  } else answers.current_section = '';
  if (fields.has('petition_number')) {
    if (answers.has_petition === 'on' && !answers.petition_number) throw new Error('Enter the petition number.');
    if (answers.has_petition !== 'on') answers.petition_number = '';
  }
  if (answers.error_type === 'no_error' && !['section_change', 'conflict'].includes(answers.request_purpose)) throw new Error('Choose the registration error shown.');
  const schedule = answers.current_schedule || [];
  if (schedule.some(id => !byId.has(id))) throw new Error('A registered section is not in this semester.');
  if (answers.schedule_status === 'listed' && !schedule.length && !answers.other_courses) throw new Error('Add your registered courses to the schedule.');
  if (answers.schedule_status === 'empty' && (schedule.length || answers.other_courses)) throw new Error('Remove the listed courses or change your registration answer.');
  if (fields.has('current_schedule') && answers.current_section && !schedule.includes(answers.current_section)) throw new Error('Include your current section in your schedule.');
  return {answers, schedule: schedule.map(id => byId.get(id))};
}

function canonicalBridgeText_(body) {
  return [body.timestamp, body.nonce, body.action, body.term, body.data].join('\n');
}

function isUniversityEmail_(email, domains) {
  return typeof email === 'string' && email.length <= 254 && /^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+$/.test(email)
    && domains.includes(email.toLowerCase().split('@')[1]);
}
