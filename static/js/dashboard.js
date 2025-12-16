// Total Clients Pie Chart
const acTypeCounts = window.chartData.acTypeCounts || {};
const pieLabels = Object.keys(acTypeCounts);
const pieData = Object.values(acTypeCounts);

const pieCtx = document.getElementById('acTypePieChart').getContext('2d');
new Chart(pieCtx, {
    type: 'pie',
    data: {
        labels: pieLabels,
        datasets: [{
            data: pieData,
            backgroundColor: pieLabels.map((_, i) =>
                `hsl(${(i * 360) / pieLabels.length}, 70%, 60%)`
            ),
            borderWidth: 1
        }]
    },
    options: {
        responsive: true,
        plugins: {
            legend: { position: 'right' },
            tooltip: {
                callbacks: {
                    label: function (context) {
                        const total = pieData.reduce((sum, val) => sum + val, 0);
                        const value = context.parsed;
                        const percent = total ? ((value / total) * 100).toFixed(2) : 0;
                        return `${context.label}: ${value} (${percent}%)`;
                    }
                }
            }
        }
    }
});

// Expired Chart
const expiredData = window.chartData.expiredByAcType || {};
const expiredLabels = Object.keys(expiredData);
const expiredValues = Object.values(expiredData);

const expiredCtx = document.getElementById('expiredChart').getContext('2d');
new Chart(expiredCtx, {
    type: 'doughnut',
    data: {
        labels: expiredLabels,
        datasets: [{
            data: expiredValues,
            backgroundColor: expiredLabels.map((_, i) =>
                `hsl(${(i * 360) / expiredLabels.length}, 70%, 50%)`
            ),
            borderWidth: 1
        }]
    },
    options: {
        responsive: true,
        plugins: {
            legend: { position: 'right' },
            tooltip: {
                callbacks: {
                    label: function (context) {
                        const total = expiredValues.reduce((a, b) => a + b, 0);
                        const value = context.parsed;
                        const percent = total ? ((value / total) * 100).toFixed(2) : 0;
                        return `${context.label}: ${value} (${percent}%)`;
                    }
                }
            }
        }
    }
});

// Watchlist & Bad (use same pattern)
const watchlistData = window.chartData.watchlistByAcType || {};
const watchlistLabels = Object.keys(watchlistData);
const watchlistValues = Object.values(watchlistData);
const watchlistCtx = document.getElementById('watchlistChart').getContext('2d');
new Chart(watchlistCtx, {
    type: 'bar',
    data: {
        labels: watchlistLabels,
        datasets: [{
            label: 'Watchlist Clients',
            data: watchlistValues,
            backgroundColor: '#ffc107'
        }]
    },
    options: {
        responsive: true,
        plugins: {
            legend: { display: false },
            tooltip: {
                callbacks: {
                    label: function(context) {
                        return `${context.label}: ${context.parsed.y}`;
                    }
                }
            }
        },
        scales: {
            y: {
                beginAtZero: true,
                title: { display: true, text: 'Number of Clients' }
            }
        }
    }
});

const badData = window.chartData.badByAcType || {};
const badLabels = Object.keys(badData);
const badValues = Object.values(badData);
const badCtx = document.getElementById('badChart').getContext('2d');
new Chart(badCtx, {
    type: 'bar',
    data: {
        labels: badLabels,
        datasets: [{
            label: 'Bad Clients',
            data: badValues,
            backgroundColor: '#dc3545'
        }]
    },
    options: {
        responsive: true,
        plugins: {
            legend: { display: false },
            tooltip: {
                callbacks: {
                    label: function(context) {
                        return `${context.label}: ${context.parsed.y}`;
                    }
                }
            }
        },
        scales: {
            y: {
                beginAtZero: true,
                title: { display: true, text: 'Number of Clients' }
            }
        }
    }
});
