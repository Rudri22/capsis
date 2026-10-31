(() => {
  document.querySelectorAll('[data-form-preview]').forEach(form => {
    form.addEventListener('submit', event => event.preventDefault());
  });
  const course = document.getElementById('id_course');
  const section = document.getElementById('id_requested_section');
  const data = document.getElementById('section-options');
  if (!course || !section || !data) return;
  const courses = new Map(JSON.parse(data.textContent).map(s => [String(s.id), String(s.course)]));
  const options = Array.from(section.options).map(o => o.cloneNode(true));
  function update() {
    const selected = section.value;
    section.replaceChildren(...options.filter(o => !o.value || courses.get(o.value) === course.value).map(o => o.cloneNode(true)));
    if (Array.from(section.options).some(o => o.value === selected)) section.value = selected;
  }
  course.addEventListener('change', update);
  update();
})();
