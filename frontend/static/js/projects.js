
document.addEventListener("DOMContentLoaded", () => {
    const tableBody = document.getElementById("projectsTableBody");
    const searchInput = document.getElementById("projectSearch");
    const profitFilter = document.getElementById("profitFilter");
    const sortSelect = document.getElementById("projectSort");
    const pageSizeSelect = document.getElementById("pageSize");

    let projects = [];
    let currentPage = 1;

    const formatNumber = (value) =>
        Number(value || 0).toLocaleString("fa-IR");

    const formatMoney = (value) =>
        formatNumber(value) + " ریال";

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[char]);
    }

    async function loadProjects() {
        try {
            const response = await fetch("/api/projects/");

            if (!response.ok) {
                throw new Error("خطا در دریافت اطلاعات");
            }

            projects = await response.json();

            updateStatistics();
            renderProjects();

        } catch (error) {
            tableBody.innerHTML = `
                <tr>
                    <td colspan="8">
                        دریافت اطلاعات پروژه‌ها ناموفق بود.
                    </td>
                </tr>
            `;

            console.error(error);
        }
    }

    function updateStatistics() {
        const totalIncome = projects.reduce(
            (sum, p) => sum + Number(p.total_income || 0), 0
        );

        const totalExpenses = projects.reduce(
            (sum, p) => sum + Number(p.total_expenses || 0), 0
        );

        const totalProfit = totalIncome - totalExpenses;

        const profitPercent = totalExpenses > 0
            ? (totalProfit / totalExpenses) * 100
            : 0;

        document.getElementById("totalProjects").textContent =
            formatNumber(projects.length);

        document.getElementById("totalIncome").textContent =
            formatMoney(totalIncome);

        document.getElementById("totalExpenses").textContent =
            formatMoney(totalExpenses);

        document.getElementById("totalProfitPercent").textContent =
            formatNumber(profitPercent.toFixed(1)) + "٪";
    }

    function getFilteredProjects() {
        let result = [...projects];

        const search = searchInput.value.trim().toLowerCase();
        const filter = profitFilter.value;
        const sort = sortSelect.value;

        if (search) {
            result = result.filter(p =>
                String(p.name).toLowerCase().includes(search)
            );
        }

        if (filter !== "all") {
            result = result.filter(
                p => p.financial_status === filter
            );
        }

        if (sort === "name") {
            result.sort((a, b) =>
                a.name.localeCompare(b.name, "fa")
            );
        } else if (sort === "income") {
            result.sort((a, b) =>
                b.total_income - a.total_income
            );
        } else if (sort === "profit") {
            result.sort((a, b) =>
                b.profit_percent - a.profit_percent
            );
        }

        return result;
    }

    function renderProjects() {
        const filtered = getFilteredProjects();
        const pageSize = Number(pageSizeSelect.value);
        const totalPages = Math.max(
            1, Math.ceil(filtered.length / pageSize)
        );

        currentPage = Math.min(currentPage, totalPages);

        const start = (currentPage - 1) * pageSize;
        const visibleProjects = filtered.slice(
            start, start + pageSize
        );

        if (visibleProjects.length === 0) {
            tableBody.innerHTML = `
                <tr>
                    <td colspan="8">پروژه‌ای یافت نشد.</td>
                </tr>
            `;
        } else {
            tableBody.innerHTML = visibleProjects.map(
                (project, index) => {
                    const statusLabels = {
                        profitable: "سودده",
                        loss: "زیان‌ده",
                        neutral: "متعادل"
                    };

                    const status = project.financial_status || "neutral";

                    return `
                        <tr>
                            <td>${formatNumber(start + index + 1)}</td>

                            <td>${escapeHTML(project.name)}</td>

                            <td>${formatMoney(project.total_income)}</td>

                            <td>${formatMoney(project.total_expenses)}</td>

                            <td>${formatMoney(project.profit)}</td>

                            <td>
                                ${formatNumber(project.profit_percent)}٪
                            </td>

                            <td>
                                <span class="project-status ${status}">
                                    ${statusLabels[status] || "نامشخص"}
                                </span>
                            </td>

                            <td>—</td>
                        </tr>
                    `;
                }
            ).join("");
        }

        document.getElementById("projectsCount").textContent =
            `جمع کل: ${formatNumber(filtered.length)} پروژه`;

        document.getElementById("currentPage").textContent =
            formatNumber(currentPage);

        document.getElementById("previousPage").disabled =
            currentPage <= 1;

        document.getElementById("nextPage").disabled =
            currentPage >= totalPages;
    }

    searchInput.addEventListener("input", () => {
        currentPage = 1;
        renderProjects();
    });

    profitFilter.addEventListener("change", () => {
        currentPage = 1;
        renderProjects();
    });

    sortSelect.addEventListener("change", () => {
        currentPage = 1;
        renderProjects();
    });

    pageSizeSelect.addEventListener("change", () => {
        currentPage = 1;
        renderProjects();
    });

    document.getElementById("previousPage").addEventListener(
        "click", () => {
            if (currentPage > 1) {
                currentPage--;
                renderProjects();
            }
        }
    );

    document.getElementById("nextPage").addEventListener(
        "click", () => {
            currentPage++;
            renderProjects();
        }
    );

    document.getElementById("exportExcel").addEventListener(
        "click", () => {
            const rows = getFilteredProjects();

            const headers = [
                "نام پروژه",
                "مجموع درآمد",
                "مجموع هزینه",
                "سود یا زیان",
                "درصد سودآوری"
            ];

            const csvRows = [
                headers,
                ...rows.map(p => [
                    p.name,
                    p.total_income,
                    p.total_expenses,
                    p.profit,
                    p.profit_percent
                ])
            ];

            const csv = "\uFEFF" + csvRows.map(row =>
                row.map(value =>
                    `"${String(value ?? "").replace(/"/g, '""')}"`
                ).join(",")
            ).join("\n");

            const blob = new Blob([csv], {
                type: "text/csv;charset=utf-8;"
            });

            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");

            link.href = url;
            link.download = "KCE-Projects.csv";
            link.click();

            URL.revokeObjectURL(url);
        }
    );

    loadProjects();
});
