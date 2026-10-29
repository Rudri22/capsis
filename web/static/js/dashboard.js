/* Chart.js is vendored locally; the tables remain usable without JavaScript. */
(() => {
  const source = document.getElementById('dashboard-chart-data');
  if (!source || !window.Chart) return;
  const data = JSON.parse(source.textContent);
  const colors = ['#147d77', '#c59a3e', '#49769b', '#786398', '#aa4561'];
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const common = {responsive:true, maintainAspectRatio:false, animation:reduced ? false : {duration:250}};
  function draw(id, config) {
    const canvas = document.getElementById(id);
    if (!canvas) return;
    new Chart(canvas, config);
    canvas.dataset.ready = 'true';
  }
  draw('chart-course', {type:'bar', data:{labels:data.courses.labels,
    datasets:[{label:'Requests',data:data.courses.values,backgroundColor:colors[0]}]},
    options:{...common, plugins:{legend:{display:false}}, scales:{y:{beginAtZero:true,ticks:{precision:0}}}}});
  draw('chart-error', {type:'doughnut',data:{labels:data.errors.labels,
    datasets:[{data:data.errors.values,backgroundColor:colors}]},options:common});
  draw('chart-status', {type:'line',data:{labels:data.status.labels,
    datasets:data.status.series.map((s,i)=>({label:s.label,data:s.values,borderColor:colors[i],
      backgroundColor:colors[i],tension:0,pointRadius:3}))},
    options:{...common, scales:{y:{beginAtZero:true,ticks:{precision:0}}}}});
})();
