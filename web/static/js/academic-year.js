const academicYear = document.querySelector('[data-academic-year]');
if (academicYear) {
  const start = academicYear.querySelector('input');
  const end = academicYear.querySelector('output');
  function updateAcademicYear() {
    end.value = /^\d{4}$/.test(start.value) && start.validity.valid
      ? `–${start.valueAsNumber + 1}`
      : '';
  }
  start.addEventListener('input', updateAcademicYear);
  window.addEventListener('pageshow', updateAcademicYear);
  updateAcademicYear();
}
