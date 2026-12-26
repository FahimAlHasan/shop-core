// Zero-dependency responsive Canvas bar chart for 7-day sales revenue.
// Reads JSON safely from Django's {{ sales_series|json_script:"sales-chart-data" }}.
document.addEventListener("DOMContentLoaded", () => {
  const canvas = document.getElementById("salesChart");
  const dataEl = document.getElementById("sales-chart-data");
  if (!canvas || !dataEl) return;

  const series = JSON.parse(dataEl.textContent || "[]");
  const ctx = canvas.getContext("2d");
  if (!ctx || series.length === 0) return;

  function drawChart() {
    const dpr = window.devicePixelRatio || 1;
    const width = canvas.parentElement.clientWidth || 600;
    const height = 240;

    canvas.width = width * dpr;
    canvas.height = height * dpr;
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const padLeft = 56;
    const padRight = 16;
    const padTop = 24;
    const padBottom = 38;
    const chartWidth = width - padLeft - padRight;
    const chartHeight = height - padTop - padBottom;

    const maxRevenue = Math.max(...series.map((d) => Number(d.revenue)), 10);
    const step = chartWidth / series.length;
    const barWidth = Math.max(step * 0.56, 14);

    ctx.clearRect(0, 0, width, height);
    ctx.font = "12px system-ui, -apple-system, sans-serif";

    // Horizontal grid lines & Y-axis labels
    const ticks = 4;
    for (let i = 0; i <= ticks; i += 1) {
      const value = (maxRevenue / ticks) * i;
      const y = padTop + chartHeight - (value / maxRevenue) * chartHeight;
      ctx.strokeStyle = "#e5e7eb";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(padLeft, y);
      ctx.lineTo(width - padRight, y);
      ctx.stroke();

      ctx.fillStyle = "#6b7280";
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      ctx.fillText(`$${value.toFixed(0)}`, padLeft - 8, y);
    }

    // Bars & X-axis labels
    series.forEach((point, idx) => {
      const rev = Number(point.revenue);
      const barHeight = (rev / maxRevenue) * chartHeight;
      const x = padLeft + idx * step + (step - barWidth) / 2;
      const y = padTop + chartHeight - barHeight;

      ctx.fillStyle = "#2563eb";
      ctx.fillRect(x, y, barWidth, barHeight);

      if (rev > 0) {
        ctx.fillStyle = "#1f2937";
        ctx.textAlign = "center";
        ctx.textBaseline = "bottom";
        ctx.fillText(`$${rev.toFixed(0)}`, x + barWidth / 2, y - 4);
      }

      ctx.fillStyle = "#6b7280";
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      ctx.fillText(point.label, x + barWidth / 2, padTop + chartHeight + 10);
    });
  }

  drawChart();
  window.addEventListener("resize", drawChart);
});
