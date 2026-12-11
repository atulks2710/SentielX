// ==========================================
// SENTINELX DASHBOARD
// ==========================================

const DASHBOARD_API = "/api/dashboard/";


// ==========================================
// LOAD MAIN DASHBOARD
// ==========================================

async function loadDashboard() {

    try {

        const response = await fetch(DASHBOARD_API);

        if (!response.ok) {
            throw new Error("Dashboard API request failed");
        }

        const result = await response.json();

        if (!result.success) {
            throw new Error(result.error || "Unable to load dashboard");
        }

        updateEndpointStats(result);
        updateActivityStats(result);
        updateSystemMetrics(result);
        updateRecentUSB(result);
        updateRecentAlerts(result);

    } catch (error) {

        console.error("[DASHBOARD ERROR]", error);

    }
}


// ==========================================
// ENDPOINT STATISTICS
// ==========================================

function updateEndpointStats(data) {

    document.getElementById("totalEndpoints").textContent =
        data.endpoints.total;

    document.getElementById("onlineEndpoints").textContent =
        data.endpoints.online;

    document.getElementById("offlineEndpoints").textContent =
        data.endpoints.offline;

    document.getElementById("totalAlerts").textContent =
        data.alerts.total;
}


// ==========================================
// SECURITY ACTIVITY STATISTICS
// ==========================================

function updateActivityStats(data) {

    document.getElementById("usbEvents").textContent =
        data.events.usb;

    document.getElementById("fileEvents").textContent =
        data.events.files;

    document.getElementById("processEvents").textContent =
        data.events.processes;

    document.getElementById("highAlerts").textContent =
        data.alerts.high;
}


// ==========================================
// SYSTEM METRICS
// ==========================================

function updateSystemMetrics(data) {

    const table = document.getElementById("systemMetricsTable");

    if (!table) return;

    table.innerHTML = "";

    if (!data.system_metrics || data.system_metrics.length === 0) {

        table.innerHTML = `
            <tr>
                <td colspan="4" class="empty-state">
                    No system metrics available
                </td>
            </tr>
        `;

        return;
    }

    data.system_metrics.forEach(system => {

        const row = document.createElement("tr");

        const values = [
            system.pc_name || "Unknown",
            `${system.cpu_usage ?? "--"}%`,
            `${system.memory_usage ?? "--"}%`,
            `${system.disk_usage ?? "--"}%`
        ];

        values.forEach(value => {

            const cell = document.createElement("td");

            cell.textContent = value;

            row.appendChild(cell);

        });

        table.appendChild(row);

    });

}


// ==========================================
// RECENT USB EVENTS
// ==========================================

function updateRecentUSB(data) {

    const table = document.getElementById("recentUsbTable");

    if (!table) return;

    table.innerHTML = "";

    const events = data.recent_activity?.usb || [];

    if (events.length === 0) {

        table.innerHTML = `
            <tr>
                <td colspan="3" class="empty-state">
                    No USB events recorded
                </td>
            </tr>
        `;

        return;
    }

    events.forEach(event => {

        const row = document.createElement("tr");

        const computer = document.createElement("td");

        computer.textContent = event.pc_name || "Unknown";

        const device = document.createElement("td");

        device.textContent = event.device_name || "Unknown";

        const statusCell = document.createElement("td");

        const badge = document.createElement("span");

        badge.className = "pill";

        const status = (event.status || "UNKNOWN").toUpperCase();

        badge.textContent = status;

        if (status === "APPROVED") {

            badge.classList.add("pill-online");

        } else if (status === "UNAUTHORIZED") {

            badge.classList.add("pill-high");

        } else {

            badge.classList.add("pill-medium");

        }

        statusCell.appendChild(badge);

        row.appendChild(computer);
        row.appendChild(device);
        row.appendChild(statusCell);

        table.appendChild(row);

    });

}


// ==========================================
// RECENT SECURITY ALERTS
// ==========================================

function updateRecentAlerts(data) {

    const container = document.getElementById("recentAlerts");

    if (!container) return;

    container.innerHTML = "";

    const alerts = data.recent_activity?.alerts || [];

    if (alerts.length === 0) {

        container.innerHTML = `
            <div class="empty-state">
                No security alerts recorded
            </div>
        `;

        return;
    }

    alerts.forEach(alert => {

        const item = document.createElement("div");

        item.style.padding = "13px 0";

        item.style.borderBottom = "1px solid #26344b";

        const title = document.createElement("div");

        title.textContent =
            alert.message ||
            alert.description ||
            alert.event ||
            "Security Alert";

        title.style.fontSize = "12px";

        title.style.fontWeight = "600";

        const details = document.createElement("div");

        details.textContent =
            `${alert.pc_name || "Unknown computer"} • ${alert.severity || "Unknown severity"}`;

        details.style.color = "#8998ad";

        details.style.fontSize = "11px";

        details.style.marginTop = "7px";

        item.appendChild(title);

        item.appendChild(details);

        container.appendChild(item);

    });

}


// ==========================================
// SENTINELX - ENDPOINT MONITORING
// ==========================================

async function loadAgents() {

    try {

        const response = await fetch("/api/endpoints/");

        if (!response.ok) {
            throw new Error("Failed to retrieve endpoints");
        }

        const result = await response.json();

        if (!result.success) {
            throw new Error(result.error || "Unable to load endpoints");
        }

        const agents = Array.isArray(result.data)
            ? result.data
            : [];

        // ----------------------------------
        // ENDPOINT STATISTICS
        // ----------------------------------

        const totalElement = document.getElementById("totalAgents");

        const onlineElement = document.getElementById("onlineAgents");

        const offlineElement = document.getElementById("offlineAgents");

        if (totalElement) {

            totalElement.textContent =
                result.total_endpoints ?? agents.length;

        }

        if (onlineElement) {

            onlineElement.textContent =
                result.online ?? agents.filter(
                    agent => (agent.status || "").toUpperCase() === "ONLINE"
                ).length;

        }

        if (offlineElement) {

            offlineElement.textContent =
                result.offline ?? agents.filter(
                    agent => (agent.status || "").toUpperCase() !== "ONLINE"
                ).length;

        }

        const table = document.getElementById("agentsTable");

        if (!table) return;

        table.innerHTML = "";

        if (agents.length === 0) {

            table.innerHTML = `
                <tr>
                    <td colspan="6" class="empty-state">
                        No registered endpoints found
                    </td>
                </tr>
            `;

            return;
        }

        // ----------------------------------
        // RENDER EACH ENDPOINT
        // ----------------------------------

        agents.forEach(agent => {

            const row = document.createElement("tr");

            // Computer name
            const name = document.createElement("td");

            name.textContent = agent.pc_name || "Unknown";

            // IP address
            const ip = document.createElement("td");

            ip.textContent = agent.ip_address || "Unknown";

            // Endpoint status
            const statusCell = document.createElement("td");

            const statusBadge = document.createElement("span");

            const status = (agent.status || "OFFLINE").toUpperCase();

            statusBadge.textContent = status;

            statusBadge.className = "pill";

            statusBadge.classList.add(
                status === "ONLINE" ? "pill-online" : "pill-offline"
            );

            statusCell.appendChild(statusBadge);

            // Last seen
            const lastSeen = document.createElement("td");

            lastSeen.textContent = agent.last_seen
                ? new Date(agent.last_seen).toLocaleString()
                : "Not available";

            // ----------------------------------
            // MONITORING INFORMATION
            // ----------------------------------

            const monitoring = agent.monitoring || {};

            const activeFolders = Array.isArray(
                monitoring.active_folders
            )
                ? monitoring.active_folders
                : [];

            const configuredFolders = Array.isArray(
                monitoring.folders
            )
                ? monitoring.folders
                : [];

            const runtimeEnabled =
                monitoring.runtime_enabled ??
                monitoring.enabled ??
                false;

            const activeCount =
                monitoring.active_folder_count ??
                activeFolders.length;

            const configuredCount = configuredFolders.length;

            // File monitoring status
            const monitoringCell = document.createElement("td");

            const monitoringBadge = document.createElement("span");

            monitoringBadge.className = "pill";

            if (runtimeEnabled === true) {

                monitoringBadge.textContent = "ENABLED";

                monitoringBadge.classList.add("pill-online");

            } else {

                monitoringBadge.textContent = "DISABLED";

                monitoringBadge.classList.add("pill-offline");

            }

            monitoringCell.appendChild(monitoringBadge);

            // ----------------------------------
            // MONITORED FOLDER COUNT
            // ----------------------------------

            const folderCell = document.createElement("td");

            const folderCount = document.createElement("span");

            folderCount.textContent =
                `${activeCount} active / ${configuredCount} configured`;

            folderCell.appendChild(folderCount);

            // ----------------------------------
            // VIEW FOLDER DETAILS BUTTON
            // ----------------------------------

            const viewButton = document.createElement("button");

            viewButton.textContent = "View";

            viewButton.className = "panel-action";

            viewButton.style.marginLeft = "10px";

            viewButton.style.cursor = "pointer";

            viewButton.addEventListener("click", () => {

                const existingRow = document.getElementById(
                    `folders-${CSS.escape(agent.pc_name || "unknown")}`
                );

                if (existingRow) {

                    existingRow.remove();

                    viewButton.textContent = "View";

                    return;
                }

                const detailsRow = document.createElement("tr");

                detailsRow.id =
                    `folders-${agent.pc_name || "unknown"}`;

                const detailsCell = document.createElement("td");

                detailsCell.colSpan = 6;

                detailsCell.style.padding = "15px 20px";

                const heading = document.createElement("strong");

                heading.textContent =
                    `Monitoring details - ${agent.pc_name || "Unknown"}`;

                detailsCell.appendChild(heading);

                // ----------------------------------
                // ACTUAL ACTIVE FOLDERS
                // ----------------------------------

                const activeHeading = document.createElement("h4");

                activeHeading.textContent =
                    `Currently monitored folders (${activeCount})`;

                activeHeading.style.marginTop = "15px";

                detailsCell.appendChild(activeHeading);

                if (activeFolders.length === 0) {

                    const message = document.createElement("p");

                    message.textContent =
                        "No active folders reported by the agent yet.";

                    detailsCell.appendChild(message);

                } else {

                    const activeList = document.createElement("ul");

                    activeFolders.forEach(folder => {

                        const item = document.createElement("li");

                        item.style.marginTop = "8px";

                        item.textContent =
                            `${folder.name || "Folder"} — ${folder.path || "Path unavailable"}`;

                        activeList.appendChild(item);

                    });

                    detailsCell.appendChild(activeList);

                }

                // ----------------------------------
                // ADMIN CONFIGURED FOLDERS
                // ----------------------------------

                const configuredHeading = document.createElement("h4");

                configuredHeading.textContent =
                    `Administrator configured folders (${configuredCount})`;

                configuredHeading.style.marginTop = "18px";

                detailsCell.appendChild(configuredHeading);

                if (configuredFolders.length === 0) {

                    const message = document.createElement("p");

                    message.textContent =
                        "No custom folders configured. The agent may be using its local default folders.";

                    detailsCell.appendChild(message);

                } else {

                    const configuredList = document.createElement("ul");

                    configuredFolders.forEach(folder => {

                        const item = document.createElement("li");

                        item.style.marginTop = "8px";

                        const folderStatus = folder.enabled
                            ? "Enabled"
                            : "Disabled";

                        item.textContent =
                            `${folder.name || "Folder"} — ${folder.path || "Path unavailable"} (${folderStatus})`;

                        configuredList.appendChild(item);

                    });

                    detailsCell.appendChild(configuredList);

                }

                detailsRow.appendChild(detailsCell);

                row.after(detailsRow);

                viewButton.textContent = "Hide";

            });

            folderCell.appendChild(viewButton);

            // ----------------------------------
            // ADD ROW CELLS
            // ----------------------------------

            row.appendChild(name);

            row.appendChild(ip);

            row.appendChild(statusCell);

            row.appendChild(lastSeen);

            row.appendChild(monitoringCell);

            row.appendChild(folderCell);

            table.appendChild(row);

        });

        // ----------------------------------
        // LAST UPDATED
        // ----------------------------------

        const updated = document.getElementById("lastUpdated");

        if (updated) {

            updated.textContent =
                "Updated: " + new Date().toLocaleTimeString();

        }

    } catch (error) {

        console.error("[ENDPOINT ERROR]", error);

    }

}


// ==========================================
// AUTOMATIC DASHBOARD REFRESH
// ==========================================

document.addEventListener("DOMContentLoaded", () => {

    loadDashboard();

    setInterval(loadDashboard, 10000);

});


// ==========================================
// LOAD ENDPOINT INFORMATION
// ==========================================

if (document.getElementById("agentsTable")) {

    loadAgents();

    setInterval(loadAgents, 10000);

}