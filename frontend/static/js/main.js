
document.addEventListener("DOMContentLoaded", () => {

    // Update dashboard timestamp
    const refreshButton = document.getElementById("refreshButton");
    const lastUpdate = document.getElementById("lastUpdate");

    if (refreshButton && lastUpdate) {
        refreshButton.addEventListener("click", () => {
            const now = new Date();

            lastUpdate.textContent = now.toLocaleTimeString("fa-IR", {
                hour: "2-digit",
                minute: "2-digit"
            });

            refreshButton.textContent = "✓ به‌روزرسانی شد";

            setTimeout(() => {
                refreshButton.textContent = "↻ به‌روزرسانی اطلاعات";
            }, 2000);
        });
    }

});
