const endpoint = "https://func-iris-g6ybnxk65myho.azurewebsites.net/api/recent";
const species = ["setosa", "versicolor", "virginica"];
const results = document.querySelector("#results");
const statusElement = document.querySelector("#status");
const chart = window.Chart && new Chart(document.querySelector("#species"), {
  type: "bar",
  data: {
    labels: species,
    datasets: [{ label: "Predictions", data: [0, 0, 0], backgroundColor: "#25775e" }],
  },
  options: { scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
});

async function refresh() {
  try {
    const response = await fetch(endpoint, { cache: "no-store", signal: AbortSignal.timeout(20000) });
    if (!response.ok) throw new Error("HTTP " + response.status);
    const rows = await response.json();
    const counts = species.map(label => rows.filter(row => row.prediction === label).length);
    const items = rows.map(row => {
      const item = document.createElement("tr");
      for (const value of [
        new Date(row.timestamp).toLocaleString(), row.fileName, row.prediction,
        (row.confidence * 100).toFixed(1) + "%", row.model_version, row.duration_ms.toFixed(2) + " ms",
      ]) {
        const cell = item.insertCell();
        cell.textContent = value;
      }
      return item;
    });
    results.replaceChildren(...items);
    if (chart) {
      chart.data.datasets[0].data = counts;
      chart.update();
    }
    statusElement.textContent = rows.length ? "Updated " + new Date().toLocaleTimeString() : "No predictions yet";
  } catch (error) {
    statusElement.textContent = "Could not refresh predictions (" + error.message + ")";
  } finally {
    setTimeout(refresh, 30000);
  }
}
refresh();
