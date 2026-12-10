
document.addEventListener("DOMContentLoaded", function () {

    // =================================
    // MONTHLY BUDGET PROGRESS BAR
    // =================================

    const progressBar = document.querySelector(".budget-progress-fill");

    if (progressBar) {
        const percentage = Number(progressBar.dataset.progress) || 0;

        progressBar.style.width =
            Math.max(0, Math.min(percentage, 100)) + "%";
    }


    // =================================
    // EXPENSE ANALYTICS CHART
    // =================================

    const canvas = document.getElementById("expenseChart");
    const dataElement = document.getElementById("chart-data");

    if (canvas && dataElement && typeof Chart !== "undefined") {

        try {
            const data = JSON.parse(dataElement.textContent);

            if (data.labels && data.labels.length > 0) {

                new Chart(canvas, {
                    type: "doughnut",

                    data: {
                        labels: data.labels,
                        datasets: [{
                            label: "Expenses",
                            data: data.values,

                            backgroundColor: [
                                "#38bdf8",
                                "#818cf8",
                                "#34d399",
                                "#fbbf24",
                                "#f87171",
                                "#c084fc",
                                "#fb923c",
                                "#94a3b8"
                            ],

                            borderWidth: 2,
                            borderColor: "#111c2e"
                        }]
                    },

                    options: {
                        responsive: true,
                        maintainAspectRatio: false,

                        plugins: {
                            legend: {
                                position: "bottom",
                                labels: {
                                    color: "#ffffff",
                                    padding: 20
                                }
                            }
                        }
                    }
                });
            }

        } catch (error) {
            console.error("Chart error:", error);
        }
    }


});// CLOSE SECTION MENU AFTER SELECTING A SECTION

const sectionMenu = document.getElementById("sectionMenu");

if (sectionMenu) {
    const sectionLinks = sectionMenu.querySelectorAll("a");

    sectionLinks.forEach(function(link) {
        link.addEventListener("click", function() {
            sectionMenu.open = false;
        });
    });
    const toast = document.getElementById("successToast");

if (toast) {
    setTimeout(function() {
        toast.style.transition = "opacity 0.4s ease";
        toast.style.opacity = "0";

        setTimeout(function() {
            toast.remove();
        }, 400);
    }, 3000);
}
}