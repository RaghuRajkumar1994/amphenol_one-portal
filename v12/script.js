document.addEventListener('DOMContentLoaded', () => {
    
    // ====================================================================
    // ✅ IMPORTANT: Replace the placeholder URL with your actual public API URL.
    // NOTE: This version uses LocalStorage to MOCK the API for self-contained functionality.
    // ====================================================================
    const BASE_API_URL = ''; 
    
    // --- CONSTANTS AND STATE MANAGEMENT ---
    const DRAFT_DAILY_KEY = 'dashboardDraftDaily';
    const DRAFT_TREND_KEY = 'dashboardDraftTrend';
    const PASSWORD_KEY = 'dashboardPassword';

    // --- SAFE STORAGE HELPERS ---
    function safeStorageGet(key) {
        try {
            return localStorage.getItem(key);
        } catch (e) {
            console.warn("Storage access blocked by browser tracking prevention.");
            return null;
        }
    }

    function safeStorageSet(key, value) {
        try {
            localStorage.setItem(key, value);
            return true;
        } catch (e) {
            console.warn("Storage access blocked by browser tracking prevention.");
            return false;
        }
    }

    // Initialize password and local mock data
    let currentPassword = safeStorageGet(PASSWORD_KEY) || 'Raghu143'; 
    let dailyTrendData = []; // Data for the trend charts (monthly data points)
    let chartInstances = {}; // Stores instances of small gauge charts
    let largeChartInstance = null; // Stores the instance of the large trend chart
    let currentDateKey = ''; // The date selected by the date picker
    let todayData = {}; // Stores data for the selected date
    let yesterdayData = {}; // Stores data for the previous date
    let productionTrendData = []; // Stores the monthly customer production breakdown data
    let customerDailyTrendData = []; // NEW: Stores detailed daily customer trend data
    let currentChartKey = null; // Track current chart for filtering
    let customerDrilldownChart = null; // Stores the instance of the customer daily output chart
    let currentChartType = null; // Track current chart type (line/bar)
    
    // Helper to find value by multiple possible keys (case-insensitive, space-insensitive)
    function getExcelValue(row, keys, defaultValue = 'N/A') {
        if (!Array.isArray(keys)) keys = [keys];
        const rowKeys = Object.keys(row);
        for (const searchKey of keys) {
            // Normalize both the search key and the row key for comparison
            const normalize = k => String(k).toLowerCase().trim().replace(/[^a-z0-9]/g, ''); 
            const target = normalize(searchKey);
            const foundKey = rowKeys.find(k => normalize(k) === target);
            if (foundKey !== undefined && row[foundKey] !== null && String(row[foundKey]).trim() !== '') {
                return row[foundKey];
            }
        }
        return defaultValue;
    }

    // Helper to identify date-like columns (DD-MM-YYYY or DD/MM/YYYY)
    function isDateColumn(key) {
        const k = String(key).trim();
        // Match DD-MM-YYYY, DD/MM/YYYY
        if (/^\d{1,2}[-/]\d{1,2}[-/]\d{2,4}$/.test(k)) return true;
        // Match numeric Excel serial dates (roughly 2020-2030 range)
        const num = Number(k);
        if (!isNaN(num) && num > 40000 && num < 60000) return true;
        return false;
    }

    // --- CHART CONFIGURATION ---
    const CHART_MAPPING = {
        machine_output_daily: { 
            title: 'MACHINE OUTPUT TREND (DAILY)',
            icon: 'fa-solid fa-industry',
            yLabel: 'Total Output Qty',
            dataKeys: ['auto_crimp_output', 'semi_crimp_output', 'soldering_output'],
            labels: ['Auto Crimp Output', 'Semi Crimp Output', 'Soldering Output'],
            type: 'bar',
            colors: ['#4361ee', '#f72585', '#4cc9f0'] // Blue, Pink, Light Blue
        },
        lv_production_value: { 
            title: 'PRODUCTION VALUE TREND', 
            icon: 'fa-solid fa-dollar-sign',
            yLabel: 'LV Production Value',
            dataKeys: ['lv_production_value', 'production_value_month'],
            labels: ['Production Value (Daily)', 'Production Value (Monthly)'],
            type: 'bar', 
            colors: ['#4361ee', '#10b981'] /* Blue & Emerald Green */
        },
        productivity_schedule: {
            title: 'PRODUCTIVITY & SCHEDULE TREND',
            icon: 'fa-solid fa-chart-line',
            yLabel: 'Percentage (%)',
            dataKeys: ['productivity_value', 'schedule_average'],
            labels: ['Productivity', 'Schedule Avg'],
            type: 'bar', // Base type
            datasetTypes: ['bar', 'bar'], // All bars
            colors: ['#2ec4b6', '#ff9f1c'] /* Teal & Orange */
        },
        msf_breakdown: { 
            title: 'MSF BREAKDOWN TIME TREND (MONTHLY TOTALS)', 
            icon: 'fa-solid fa-cogs',
            yLabel: 'MSF Breakdown Time (Hours)',
            dataKeys: ['msf_p2', 'msf_p7'],
            labels: ['MSF P2', 'MSF P7'],
            type: 'bar',
            stacked: false,
            colors: ['#7209b7', '#b5179e'] /* Purple & Magenta */
        },
        msf_breakdown_daily: { 
            title: 'MSF BREAKDOWN TIME TREND (DAILY)', 
            icon: 'fa-solid fa-clock',
            yLabel: 'MSF Breakdown Time (Hours)',
            dataKeys: ['msf_p2_daily', 'msf_p7_daily'],
            labels: ['MSF P2 Daily', 'MSF P7 Daily'],
            type: 'bar',
            stacked: false,
            colors: ['#7209b7', '#b5179e']
        },
        assembly_breakdown: { 
            title: 'ASSEMBLY BREAKDOWN TIME TREND (MONTHLY TOTALS)', 
            icon: 'fa-solid fa-tools',
            yLabel: 'Assembly Breakdown Time (Hours)',
            dataKeys: ['assembly_p2', 'assembly_p7'],
            labels: ['Assembly P2', 'Assembly P7'],
            type: 'bar',
            stacked: false,
            colors: ['#3a0ca3', '#f72585'] /* Dark Blue & Pink */
        },
        assembly_breakdown_daily: { 
            title: 'ASSEMBLY BREAKDOWN TIME TREND (DAILY)', 
            icon: 'fa-solid fa-wrench',
            yLabel: 'Assembly Breakdown Time (Hours)',
            dataKeys: ['assembly_p2_daily', 'assembly_p7_daily'],
            labels: ['Assembly P2 Daily', 'Assembly P7 Daily'],
            type: 'bar',
            stacked: false,
            colors: ['#3a0ca3', '#f72585']
        },
        man_hour_efficiency: {
            title: 'MAN HOUR EFFICIENCY TREND (%)',
            icon: 'fa-solid fa-percent',
            yLabel: 'Efficiency (%)',
            dataKeys: ['overall_efficiency', 'msf_efficiency', 'assy_efficiency'],
            labels: ['Overall Efficiency', 'MSF Efficiency', 'Assembly Efficiency'],
            type: 'line',
            colors: ['#8b5cf6', '#4361ee', '#10b981']
        },
        cuts_average: { 
            title: 'SHIFT BREAKDOWN AVERAGE TREND', 
            icon: 'fa-solid fa-scissors',
            yLabel: 'Average Cuts/Hour',
            dataKeys: ['auto_crimp_avg', 'semi_crimp_avg', 'soldering_avg'],
            labels: ['Auto Crimp Avg', 'Semi Crimp Avg', 'Soldering Avg'],
            type: 'bar',
            colors: ['#4cc9f0', '#4895ef', '#3f37c9'] /* Light Blue, Blue, Indigo */
        },
        head_count_trend: {
            title: 'HEAD COUNT TREND',
            icon: 'fa-solid fa-users',
            yLabel: 'Number of Employees',
            dataKeys: ['head_count_p2', 'head_count_p7'],
            labels: ['Head Count P2', 'Head Count P7'],
            type: 'bar',
            stacked: true,
            colors: ['#5a189a', '#e0aaff'] // Purple, Light Purple
        }
    };


    // --- UTILITY: API CALL WRAPPER ---
    async function makeApiCall(endpoint, method = 'GET', data = null) {
        try {
            const options = {
                method: method,
                headers: {
                    'Content-Type': 'application/json'
                }
            };
            
            if (data) {
                options.body = JSON.stringify(data);
            }

            const response = await fetch(`${BASE_API_URL}${endpoint}`, options);

            if (!response.ok) {
                // Handle 404s gracefully for GET requests (return empty data)
                if (response.status === 404 && method === 'GET') {
                    if (endpoint.includes('trend_chart_data') || endpoint.includes('/trend/')) return [];
                    return {};
                }
                throw new Error(`API Error: ${response.statusText}`);
            }

            return await response.json();
        } catch (error) {
            console.error("API Call Failed:", error);
            // Return empty structures on failure to prevent UI crash
            if (method === 'GET') {
                 if (endpoint.includes('trend_chart_data') || endpoint.includes('/trend/')) return [];
                 return {};
            }
            return { status: 'error', message: error.message };
        }
    }

    // --- DRAFT MANAGEMENT ---
    function saveDailyDraft() {
        const formData = getFormData('daily-update-form');
        const draft = {
            date: currentDateKey,
            data: formData
        };
        if (safeStorageSet(DRAFT_DAILY_KEY, JSON.stringify(draft))) {
            document.getElementById('daily-draft-indicator').style.display = 'inline';
        }
    }

    function saveTrendDraft() {
        const listContainer = document.getElementById('trend-data-list');
        const trendData = Array.from(listContainer.querySelectorAll('.trend-item-entry')).map(item => {
            const inputs = item.querySelectorAll('input');
            return {
                customer_name: inputs[0].value,
                overall_output: parseFloat(inputs[1].value) || 0,
                percentage_input: parseFloat(inputs[2].value) || 0
            };
        });
        const draft = { month: getMonthYearKey(currentDateKey), data: trendData };
        if (safeStorageSet(DRAFT_TREND_KEY, JSON.stringify(draft))) {
            document.getElementById('trend-draft-indicator').style.display = 'inline';
        }
    }

    function clearDraft(key) {
        try {
            localStorage.removeItem(key);
            if (key === DRAFT_DAILY_KEY) document.getElementById('daily-draft-indicator').style.display = 'none';
            if (key === DRAFT_TREND_KEY) document.getElementById('trend-draft-indicator').style.display = 'none';
        } catch (e) {}
    }

    // --- UTILITY: DATE FORMATTING & MANAGEMENT ---
    function formatValue(value, isFloat = false, places = 2, defaultVal = 0) {
        if (typeof value === 'string') {
            const normalized = value.trim().replace(/,/g, '');
            value = normalized === '' ? NaN : parseFloat(normalized);
        }
        if (typeof value !== 'number' || isNaN(value)) {
            value = defaultVal;
        }
        return isFloat ? value.toFixed(places) : Math.round(value).toLocaleString();
    }

    function formatDate(date) {
        const d = new Date(date);
        let month = '' + (d.getMonth() + 1);
        let day = '' + d.getDate();
        const year = d.getFullYear();

        if (month.length < 2) month = '0' + month;
        if (day.length < 2) day = '0' + day;

        return [year, month, day].join('-');
    }

    function formatDisplayDate(dateString) {
        const date = new Date(dateString);
        return date.toLocaleDateString('en-US', { day: 'numeric', month: 'long', year: 'numeric' });
    }

    function getYesterdayDate(todayString) {
        const today = new Date(todayString);
        const yesterday = new Date(today);
        yesterday.setDate(today.getDate() - 1);
        return formatDate(yesterday);
    }
    
    function getMonthYearDisplay(dateString) {
        const date = new Date(dateString);
        return date.toLocaleDateString('en-US', { month: 'long', year: 'numeric' }).toUpperCase();
    }
    
    function getMonthYearKey(dateString) {
        const date = new Date(dateString);
        const year = date.getFullYear();
        let month = '' + (date.getMonth() + 1);
        if (month.length < 2) month = '0' + month;
        return `${year}-${month}`;
    }
    
    // --- UTILITY: EXCEL FILE READING ---
    function readExcelFile(file) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = (e) => {
                try {
                    const data = new Uint8Array(e.target.result);
                    const workbook = XLSX.read(data, { type: 'array' });
                    // Assuming the first sheet holds the relevant data
                    const sheetName = workbook.SheetNames[0];
                    const worksheet = workbook.Sheets[sheetName];
                    const json = XLSX.utils.sheet_to_json(worksheet);
                    console.log("Raw data read from Excel:", json); // Log raw Excel data
                    // Filter out rows that are completely empty
                    const cleanedJson = json.filter(row => Object.values(row).some(val => val !== null && val !== ''));
                    resolve(cleanedJson);
                } catch (error) {
                    console.error("Excel Read Error:", error);
                    reject(new Error("Error reading the Excel file. Please ensure it's a valid format."));
                }
            };
            reader.onerror = (error) => reject(new Error("File read error."));
            reader.readAsArrayBuffer(file);
        });
    }

    // --- MODAL CONTROL ---
    function openModal(id) {
        const modal = document.getElementById(id);
        modal.style.display = 'flex';
        modal.dataset.isDirty = 'false'; // Reset dirty flag on open
    }

    function closeModal(id) {
        document.getElementById(id).style.display = 'none';
        // Clear file input status on close
        if (id === 'daily-update-modal') {
            document.getElementById('dailyFileInput').value = '';
            document.getElementById('daily-upload-status').textContent = '';
        } else if (id === 'trend-update-modal') {
            document.getElementById('trendFileInput').value = '';
            document.getElementById('trend-upload-status').textContent = '';
            document.getElementById('trend-search-input').value = '';
            // Reset visibility of all items
            document.querySelectorAll('.trend-item-entry').forEach(item => item.style.display = '');
        } else if (id === 'chart-trend-update-modal') { // NEW
            document.getElementById('chartTrendFileInput').value = '';
            document.getElementById('chart-trend-upload-status').textContent = '';
            // Reset visibility of all items
            document.querySelectorAll('.chart-trend-item-entry').forEach(item => item.style.display = '');
        } else if (id === 'chart-modal') {
            document.getElementById('chart-start-date').value = '';
            document.getElementById('chart-end-date').value = '';
        } else if (id === 'partwise-modal') {
            document.getElementById('partwiseFileInput').value = '';
            const searchInput = document.getElementById('partwise-search-input');
            if (searchInput) {
                searchInput.value = '';
                searchInput.style.width = '0';
                searchInput.style.opacity = '0';
                searchInput.style.pointerEvents = 'none';
            }
        }
    }
    
    // --- NEW: CONFIRMATION MODAL ---
    function openConfirmation(message, onConfirmCallback) {
        const confirmModal = document.getElementById('confirmation-modal');
        const confirmMsg = document.getElementById('confirmation-message');
        const confirmBtn = document.getElementById('confirm-action-btn');

        if (!confirmModal || !confirmMsg || !confirmBtn) {
            console.error("Confirmation modal elements not found! Please add the modal HTML to your page.");
            // Fallback to native confirm for safety
            if (confirm(message)) {
                onConfirmCallback();
            }
            return;
        }

        confirmMsg.textContent = message;

        // This is important to avoid multiple listeners stacking up from previous calls
        const newConfirmBtn = confirmBtn.cloneNode(true);
        confirmBtn.parentNode.replaceChild(newConfirmBtn, confirmBtn);

        newConfirmBtn.addEventListener('click', () => {
            onConfirmCallback();
            closeModal('confirmation-modal');
        });

        openModal('confirmation-modal');
    }

    // --- UI UPDATES ---
    function updateUI(data) {
        // --- DATA STATE UPDATE ---
        todayData = data.today || {};
        yesterdayData = data.yesterday || {};
        productionTrendData = data.trend || [];
        customerDailyTrendData = data.customer_daily_trend_data || []; // NEW

        // Calculate efficiency metrics for every point in the trend data
        dailyTrendData = (data.trend_chart_data || []).map(d => {
            const inMSF = parseFloat(d.input_man_hours_msf) || 0;
            const inASSY = parseFloat(d.input_man_hours_assy) || 0;
            const outMSF = parseFloat(d.output_man_hours_msf) || 0;
            const outASSY = parseFloat(d.output_man_hours_assy) || 0;
            const totalIn = inMSF + inASSY;
            const totalOut = outMSF + outASSY;
            return {
                ...d,
                overall_efficiency: totalIn > 0 ? (totalOut / totalIn) * 100 : 0,
                msf_efficiency: inMSF > 0 ? (outMSF / inMSF) * 100 : 0,
                assy_efficiency: inASSY > 0 ? (outASSY / inASSY) * 100 : 0
            };
        });

        // --- DATE DISPLAY UPDATES ---
        const yesterdayDisplay = formatDisplayDate(getYesterdayDate(currentDateKey));
        const monthYearDisplay = getMonthYearDisplay(currentDateKey);

        document.getElementById('yesterday-date-display-header').textContent = `(${yesterdayDisplay})`;
        document.getElementById('yesterday-date-display-cuts').textContent = `(${yesterdayDisplay})`;
        document.getElementById('yesterday-date-display-breakdown').textContent = `(${yesterdayDisplay})`;
        document.getElementById('current-month-year-display').textContent = `(${monthYearDisplay})`;
        document.getElementById('current-month-display').textContent = `(${monthYearDisplay})`;

        // Panel Data (Today's Data)
        const dailyValues = todayData.daily_values || {};
        const monthlyTotals = todayData.monthly_totals || {};
        const cutsAverages = todayData.cuts_averages || {};
        const breakdownTime = todayData.breakdown_time || {};
        const headCount = todayData.head_count || {};

        // Calculate Schedule Average from Customer Trend Data (Average of Percentage Input)
        let scheduleAvg = dailyValues.schedule_average || 0;
        if (productionTrendData && productionTrendData.length > 0) {
            const totalPct = productionTrendData.reduce((sum, item) => sum + (parseFloat(item.percentage_input) || 0), 0);
            scheduleAvg = totalPct / productionTrendData.length;
        }

        document.getElementById('production-value-today').textContent = formatValue(dailyValues.lv_production_value);
        document.getElementById('produced-qty-today-val').textContent = formatValue(dailyValues.produced_qty_daily);
        document.getElementById('productivity-value').textContent = `${formatValue(dailyValues.productivity_value, true, 1)}%`;
        document.getElementById('schedule-value').textContent = `${formatValue(scheduleAvg, true, 1)}%`;

        // Calculate Monthly Average Head Count from daily historical data
        const monthKey = getMonthYearKey(currentDateKey);
        const monthEntries = dailyTrendData.filter(d => d.date && d.date.startsWith(monthKey));
        
        let avgHC2 = 0;
        let avgHC7 = 0;
        
        if (monthEntries.length > 0) {
            const sumHC2 = monthEntries.reduce((acc, d) => acc + (parseFloat(d.head_count_p2) || 0), 0);
            const sumHC7 = monthEntries.reduce((acc, d) => acc + (parseFloat(d.head_count_p7) || 0), 0);
            avgHC2 = sumHC2 / monthEntries.length;
            avgHC7 = sumHC7 / monthEntries.length;
        }

        document.getElementById('avg-head-count-p2').textContent = formatValue(avgHC2, true, 1);
        document.getElementById('avg-head-count-p7').textContent = formatValue(avgHC7, true, 1);

        // Monthly Totals
        document.getElementById('auto-crimp-output').textContent = formatValue(monthlyTotals.auto_crimp_output);
        document.getElementById('semi-crimp-output').textContent = formatValue(monthlyTotals.semi_crimp_output);
        document.getElementById('soldering-output').textContent = formatValue(monthlyTotals.soldering_output);
        
        // Head Count
        document.getElementById('head-count-p2').textContent = formatValue(headCount.plant_2);
        document.getElementById('head-count-p7').textContent = formatValue(headCount.plant_7);

        // Shift Breakdown (Use today's data or yesterday's if today is empty)
        const displayShiftData = todayData.shift_breakdown || yesterdayData.shift_breakdown || {}; 
        
        document.getElementById('auto-crimp-shift-a').textContent = formatValue((displayShiftData.auto_crimp || {}).shift_a);
        document.getElementById('auto-crimp-shift-b').textContent = formatValue((displayShiftData.auto_crimp || {}).shift_b);
        document.getElementById('auto-crimp-shift-c').textContent = formatValue((displayShiftData.auto_crimp || {}).shift_c);

        document.getElementById('semi-crimp-shift-a').textContent = formatValue((displayShiftData.semi_crimp || {}).shift_a);
        document.getElementById('semi-crimp-shift-b').textContent = formatValue((displayShiftData.semi_crimp || {}).shift_b);
        document.getElementById('semi-crimp-shift-c').textContent = formatValue((displayShiftData.semi_crimp || {}).shift_c);

        document.getElementById('soldering-shift-a').textContent = formatValue((displayShiftData.soldering || {}).shift_a);
        document.getElementById('soldering-shift-b').textContent = formatValue((displayShiftData.soldering || {}).shift_b);
        document.getElementById('soldering-shift-c').textContent = formatValue((displayShiftData.soldering || {}).shift_c);

        // Cuts Averages
        document.getElementById('auto-crimp-average').textContent = formatValue(cutsAverages.auto_crimp_average, true);
        document.getElementById('semi-crimp-average').textContent = formatValue(cutsAverages.semi_crimp_average, true);
        document.getElementById('soldering-average').textContent = formatValue(cutsAverages.soldering_average, true);
        
        // Breakdown Time (Daily)
        document.getElementById('msf-plant-2').textContent = formatValue(breakdownTime.msf_plant_2, true);
        document.getElementById('msf-plant-7').textContent = formatValue(breakdownTime.msf_plant_7, true);
        document.getElementById('assembly-plant-2').textContent = formatValue(breakdownTime.assembly_plant_2, true);
        document.getElementById('assembly-plant-7').textContent = formatValue(breakdownTime.assembly_plant_7, true);
        
        // Breakdown Time (Monthly Totals)
        document.getElementById('m-total-msf-p2').textContent = formatValue(breakdownTime.m_total_msf_p2, true);
        document.getElementById('m-total-msf-p7').textContent = formatValue(breakdownTime.m_total_msf_p7, true);
        document.getElementById('m-total-assembly-p2').textContent = formatValue(breakdownTime.m_total_assembly_p2, true);
        document.getElementById('m-total-assembly-p7').textContent = formatValue(breakdownTime.m_total_assembly_p7, true);
        
        // Production Value (Month) - Manually Updated
        document.getElementById('production-value-yesterday').textContent = formatValue(monthlyTotals.production_value_month);
        
        // Customer Trend Table
        updateTrendTable(productionTrendData); 

        // Charts
        initializeGauges(dailyValues.productivity_value || 0, scheduleAvg);
    }
    
    // --- DATA FETCHING ---
    async function fetchDashboardData(date) {
        currentDateKey = date;
        const yesterdayKey = getYesterdayDate(date);
        const monthKey = getMonthYearKey(date);
        
        console.log(`Fetching data for date: ${date}, yesterday: ${yesterdayKey}, month: ${monthKey}`);
        
        try {
            // Fetch today's data (daily dashboard values and monthly totals)
            const todayResult = await makeApiCall(`/data/${date}`, 'GET');
            
            // Fetch yesterday's data (for comparison/shift breakdown panel)
            const yesterdayResult = await makeApiCall(`/data/${yesterdayKey}`, 'GET');
            
            // Fetch monthly customer trend data
            const trendResult = await makeApiCall(`/trend/${monthKey}`, 'GET');
            
            // Fetch trend chart data (monthly points)
            const trendChartResult = await makeApiCall('/trend_chart_data', 'GET');

            const dashboardData = {
                today: todayResult,
                yesterday: yesterdayResult,
                trend: trendResult,
                trend_chart_data: trendChartResult,
                customer_daily_trend_data: await makeApiCall(`/get_customer_daily_trend_data/${monthKey}`, 'GET') // NEW
            };
            console.log("Fetched dashboard data - productionTrendData (aggregated):", dashboardData.trend);
            console.log("Fetched dashboard data - customerDailyTrendData (raw):", dashboardData.customer_daily_trend_data);
            
            // SQL Verification Logging
            const source = todayResult.storage_source || "Unknown";
            console.log(`%c[STORAGE VERIFICATION] Data source for ${date}: ${source}`, "color: #4f46e5; font-weight: bold; font-size: 1.1em;");
            const statusEl = document.getElementById('db-storage-status');
            if (statusEl) {
                statusEl.textContent = `STORAGE: ${source}`;
                statusEl.style.color = source.includes("SQL") ? "var(--success-color)" : "var(--warning-color)";
            }

            updateUI(dashboardData);
            
        } catch (error) {
            console.error('Error fetching dashboard data:', error);
            // Optionally, update the UI with zeros or an error message
            updateUI({}); 
        }
    }

    // ... (Chart Rendering, Trend Table Management, Form/File Utilities remain the same) ...

    function initializeGauges(productivityValue, scheduleValue) {
        const productivityCtx = document.getElementById('productivityChart').getContext('2d');
        const scheduleCtx = document.getElementById('scheduleChart').getContext('2d');
        
        // Clear previous instances
        if (chartInstances.productivity) chartInstances.productivity.destroy();
        if (chartInstances.schedule) chartInstances.schedule.destroy();

        // Clamp values for chart display (0-100) to prevent rendering issues if > 100%
        const prodDisplay = Math.min(Math.max(productivityValue, 0), 100);
        const schedDisplay = Math.min(Math.max(scheduleValue, 0), 100);

        const commonOptions = () => ({
            responsive: true,
            maintainAspectRatio: true,
            cutout: '80%',
            circumference: 270,
            rotation: 225,
            plugins: {
                legend: { display: false },
                tooltip: { enabled: false },
                datalabels: {
                    display: false // Value is displayed via HTML span
                },
                title: { display: false }
            },
            elements: {
                arc: {
                    borderRadius: 10 // Round the ends of the bars
                }
            }
        });

        // Create Gradient Fill based on value
        const getGradient = (ctx, value) => {
            if (document.body.getAttribute('data-theme') === 'dark') {
                const gradient = ctx.createLinearGradient(0, 0, 150, 0);
                gradient.addColorStop(0, '#ff8c00'); 
                gradient.addColorStop(1, '#ffcc80'); 
                return gradient;
            }

            const gradient = ctx.createLinearGradient(0, 0, 150, 0);
            // Special "Spectrum" Gradient (Multiple Fill Colours)
            // Blends Blue -> Magenta -> Gold
            gradient.addColorStop(0, '#4158D0'); 
            gradient.addColorStop(0.5, '#C850C0'); 
            gradient.addColorStop(1, '#FFCC70'); 
            return gradient;
        };

        // Productivity Chart
        const productivityData = {
            datasets: [{
                data: [prodDisplay, 100 - prodDisplay],
                // Use the spectrum gradient, and a subtle transparent track
                backgroundColor: [getGradient(productivityCtx, prodDisplay), 'rgba(128, 128, 128, 0.1)'],
                borderColor: ['transparent', 'transparent'],
                borderWidth: 0
            }]
        };

        chartInstances.productivity = new Chart(productivityCtx, {
            type: 'doughnut',
            data: productivityData,
            options: commonOptions()
        });

        // Schedule Chart
        const scheduleData = {
            datasets: [{
                data: [schedDisplay, 100 - schedDisplay],
                backgroundColor: [getGradient(scheduleCtx, schedDisplay), 'rgba(128, 128, 128, 0.1)'],
                borderColor: ['transparent', 'transparent'],
                borderWidth: 0
            }]
        };

        chartInstances.schedule = new Chart(scheduleCtx, {
            type: 'doughnut',
            data: scheduleData,
            options: commonOptions()
        });
    }

    // --- CHART RENDERING (LARGE TREND CHART) ---
    function renderLargeTrendChart(chartKey, data) {
        const config = CHART_MAPPING[chartKey];
        if (!config) {
            console.error(`Invalid chart key: ${chartKey}`);
            return;
        }

        const canvas = document.getElementById('largeTrendChart');
        const ctx = canvas.getContext('2d');
        document.getElementById('chart-title').innerHTML = `<i class="${config.icon}"></i> ${config.title}`;
        
        // Determine chart type and update toggle button
        const chartType = currentChartType || config.type;
        const toggleBtn = document.getElementById('toggle-chart-type-btn');
        if (toggleBtn) {
            toggleBtn.innerHTML = chartType === 'bar' ? '<i class="fa-solid fa-chart-bar"></i>' : '<i class="fa-solid fa-chart-line"></i>';
        }

        // Destroy previous chart instance
        if (largeChartInstance) {
            largeChartInstance.destroy();
        }
        
        // Helper to resolve CSS variable value
        const resolveColor = (colorVar) => {
            if (colorVar && colorVar.startsWith('var(')) {
                const match = colorVar.match(/var\(([^)]+)\)/);
                const varName = match ? match[1] : colorVar;
                const val = getComputedStyle(document.documentElement).getPropertyValue(varName).trim();
                return val || '#666666'; // Fallback color to prevent crash
            }
            return colorVar;
        };

        // Helper to convert Hex to RGBA for gradients
        const hexToRgba = (color, alpha) => {
            // Handle Hex
            if (/^#([A-Fa-f0-9]{3}){1,2}$/.test(color)) {
                let c = color.substring(1).split('');
                if (c.length === 3) {
                    c = [c[0], c[0], c[1], c[1], c[2], c[2]];
                }
                c = '0x' + c.join('');
                return 'rgba(' + [(c >> 16) & 255, (c >> 8) & 255, c & 255].join(',') + ',' + alpha + ')';
            }
            // Handle RGB/RGBA (Computed styles often return rgb even for hex vars)
            if (color.startsWith('rgb')) {
                const rgb = color.match(/\d+/g);
                if (rgb && rgb.length >= 3) {
                    return `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${alpha})`;
                }
            }
            return color;
        };

        // NEW: Dark Mode Check
        const isDarkMode = document.body.getAttribute('data-theme') === 'dark';
        const darkOrangePalette = ['#ff8c00', '#ffaa33', '#ffc266'];
        
        // NEW: High Visibility Colors for Dark Mode
        const textColor = isDarkMode ? '#ffffff' : getComputedStyle(document.documentElement).getPropertyValue('--text-color').trim();
        const gridColor = isDarkMode ? 'rgba(255, 255, 255, 0.15)' : 'rgba(0, 0, 0, 0.05)';

        // Create Gradient Helper
        const createGradient = (ctx, color) => {
            const gradient = ctx.createLinearGradient(0, 0, 0, 600); // Taller gradient
            gradient.addColorStop(0, hexToRgba(color, 0.7)); 
            gradient.addColorStop(1, hexToRgba(color, 0.05)); 
            return gradient;
        };

        // Filter out any points without a date or essential data for robustness
        const cleanedData = data.filter(d => d.date);
        
        const labels = cleanedData.map(d => d.date);

        let datasets = [];
        const isMultiDataset = Array.isArray(config.dataKeys);
        
        if (isMultiDataset) {
            config.dataKeys.forEach((key, index) => {
                let color = resolveColor(config.colors[index]);
                
                if (isDarkMode) {
                    color = darkOrangePalette[index % darkOrangePalette.length];
                }
                
                // Determine specific type for this dataset: Toggle overrides all, otherwise use config mix
                let dsType = currentChartType || (config.datasetTypes ? config.datasetTypes[index] : config.type);
                
                datasets.push({
                    label: config.labels[index],
                    data: cleanedData.map(d => {
                        const val = d[key] || 0;
                        return (config.yLabel && config.yLabel.includes('%')) ? parseFloat(val.toFixed(1)) : Math.round(val);
                    }),
                    borderColor: color,
                    backgroundColor: (dsType === 'bar' || dsType === 'line') ? createGradient(ctx, color) : color,
                    type: dsType,
                    tension: 0.4,
                    fill: dsType === 'line' && !isMultiDataset, // Only fill if it's a single line chart (like Production Value)
                    borderWidth: 2,
                    pointRadius: 4,
                    pointHoverRadius: 8,
                    yAxisID: 'y',
                    barThickness: 30, // Wider bars as requested
                    borderRadius: 0
                });
            });
        } else {
            let color = resolveColor(config.color);
            
            if (isDarkMode) {
                color = darkOrangePalette[0];
            }
            let dsType = currentChartType || config.type;
            
            datasets.push({
                label: config.title,
                data: cleanedData.map(d => {
                    const val = d[config.dataKey] || 0;
                    return (config.yLabel && config.yLabel.includes('%')) ? parseFloat(val.toFixed(1)) : Math.round(val);
                }),
                backgroundColor: createGradient(ctx, color),
                borderColor: color,
                type: dsType,
                tension: 0.4,
                fill: dsType === 'line', // Fill single line charts for "Area" effect
                borderWidth: 2,
                pointRadius: 4,
                pointHoverRadius: 8,
                yAxisID: 'y',
                barThickness: 30, // Wider bars as requested
                borderRadius: 0
            });
        }

        largeChartInstance = new Chart(ctx, {
            data: {
                labels: labels,
                datasets: datasets
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                layout: {
                    padding: {
                        top: 20,
                        bottom: 10
                    }
                },
                animation: {
                    duration: 1000,
                    easing: 'easeOutQuart',
                },
                interaction: {
                    mode: 'index',
                    intersect: false,
                },
                plugins: {
                    legend: {
                        position: 'top',
                        labels: {
                            font: { size: 14, weight: 'bold' },
                            padding: 20,
                            usePointStyle: true,
                            color: textColor,
                        }
                    },
                    title: {
                        display: true,
                        text: config.title,
                        color: textColor,
                        font: { size: 20, weight: 'bold' },
                        padding: { bottom: 20 }
                    },
                    zoom: {
                        pan: {
                            enabled: true,
                            mode: 'x'
                        },
                        zoom: {
                            wheel: { enabled: true },
                            pinch: { enabled: true },
                            mode: 'x'
                        }
                    },
                    datalabels: {
                        color: textColor,
                        display: 'auto',
                        font: { weight: 'bold' }
                    }
                },
                scales: {
                    x: {
                        stacked: config.stacked || false,
                        grid: { 
                            display: true,
                            color: gridColor,
                            borderColor: gridColor
                        },
                        ticks: { 
                            color: textColor,
                            font: { size: 14, weight: '600' },
                            maxRotation: 45,
                            minRotation: 0
                        }
                    },
                    y: {
                        stacked: config.stacked || false,
                        title: {
                            display: true,
                            text: config.yLabel,
                            font: { size: 16, weight: 'bold' },
                            color: textColor,
                        },
                        grid: { 
                            display: true,
                            color: gridColor,
                            borderColor: gridColor
                        },
                        ticks: { 
                            color: textColor,
                            font: { size: 14, weight: '600' }
                        }
                    }
                }
            }
        });
    }
    
    // --- CHART SHORTCUT HANDLER ---
    function handleChartClick(chartKey) {
        if (dailyTrendData.length === 0) {
            alert('No trend data available to display. Please upload chart trend data via the menu.');
            return;
        }
        currentChartKey = chartKey;
        currentChartType = null; // Reset to null to allow mixed types (datasetTypes) to render by default
        
        openModal('chart-modal'); // Open modal first so canvas has dimensions
        renderLargeTrendChart(chartKey, dailyTrendData);
    }

    function filterAndRenderChart() {
        if (!currentChartKey) return;

        const startDate = document.getElementById('chart-start-date').value;
        const endDate = document.getElementById('chart-end-date').value;
        
        let filteredData = dailyTrendData;

        if (startDate || endDate) {
            filteredData = dailyTrendData.filter(item => {
                if (!item.date) return false;
                const itemDate = new Date(item.date);
                let isValid = true;
                if (startDate) isValid = isValid && (itemDate >= new Date(startDate));
                if (endDate) isValid = isValid && (itemDate <= new Date(endDate));
                return isValid;
            });
        }

        renderLargeTrendChart(currentChartKey, filteredData);
    }

    function updateTrendTable(data) {
        const listContainer = document.getElementById('customer-breakdown-list');
        listContainer.innerHTML = '';
        if (data.length === 0) {
            listContainer.innerHTML = '<div style="text-align: center; color: var(--warning-color); padding: 20px;">No Customer Production Breakdown data for this month.</div>';
            return;
        }
        
        console.log("Updating customer trend table with aggregated data:", data);
        data.forEach(item => {
            const itemDiv = document.createElement('div');
            itemDiv.className = 'customer-item';
            itemDiv.style.cursor = 'pointer';
            itemDiv.title = 'Click to view part number details';

            const pctValue = parseFloat(item.percentage_input) || 0;
            const isLowPerformance = pctValue < 80;
            const isTargetMet = pctValue >= 100;

            const nameStyle = isLowPerformance ? 'style="color: var(--error-color); font-weight: 800;"' : '';
            const pctColor = isTargetMet ? 'var(--success-color)' : (isLowPerformance ? 'var(--error-color)' : 'var(--accent-color-1)');

            itemDiv.innerHTML = `
                <span ${nameStyle}>${item.customer_name || 'N/A'}</span>
                <span class="customer-output">${formatValue(item.overall_output)}</span>
                <span class="customer-percentage" style="color: ${pctColor}; font-weight: 800;">${formatValue(item.percentage_input, true, 0)}%</span>
            `;
            itemDiv.onclick = () => showCustomerDrilldown(item.customer_name);
            listContainer.appendChild(itemDiv);
        });
    }

    function createTrendItem(item = {}, index) {
        const div = document.createElement('div');
        div.className = 'trend-item-entry';
        div.setAttribute('data-index', index);
        div.innerHTML = `
            <input type="text" name="customer_name" class="modal-input" placeholder="Customer Name" value="${item.customer_name || ''}" required>
            <input type="number" name="overall_output" class="modal-input" placeholder="Overall Output" value="${item.overall_output || 0}" required>
            <input type="number" name="percentage_input" class="modal-input" placeholder="Percentage (%)" value="${item.percentage_input || 0}" step="any" required>
            <button type="button" class="control-btn remove-trend-btn" style="background-color: var(--error-color);">REMOVE</button>
        `;
        return div;
    }

    function addTrendItem(item = {}) {
        const listContainer = document.getElementById('trend-data-list');
        const index = listContainer.querySelectorAll('.trend-item-entry').length;
        listContainer.appendChild(createTrendItem(item, index));
        document.getElementById('trend-update-modal').querySelector('.modal-body').scrollTop = document.getElementById('trend-update-modal').querySelector('.modal-body').scrollHeight;
        document.getElementById('trend-update-modal').dataset.isDirty = 'true'; // Mark as dirty
    }

    async function handleCustomerDetailFileSelect(event) {
        const file = event.target.files[0];
        if (!file) return;
        try {
            console.log("Customer detail file selected:", file.name);
            const data = await readExcelFile(file);
            await processCustomerDetailFileData(data);
        } catch (error) {
            alert(`Error: ${error.message}`);
        } finally {
            event.target.value = '';
        }
    }

    async function processCustomerDetailFileData(dataRows) {
        if (dataRows.length === 0) return;
        console.log("Processing raw customer detail data from Excel:", dataRows);

        const monthKey = getMonthYearKey(currentDateKey);
        
        // Robustly identify date columns from all unique keys present in the data rows
        const allKeys = new Set();
        dataRows.forEach(row => Object.keys(row).forEach(k => allKeys.add(k)));
        const dateCols = Array.from(allKeys).filter(isDateColumn);

        console.log("Identified Date Columns for processing:", dateCols);

        const customerAgg = {};

        dataRows.forEach(row => {
            const customer = getExcelValue(row, ['Customer Name', 'Customer']);
            const schedule = parseFloat(getExcelValue(row, ['Schedule'], 0)) || 0;
            
            let totalOutput = 0;
            dateCols.forEach(col => {
                totalOutput += parseFloat(row[col]) || 0;
            });

            if (!customerAgg[customer]) {
                customerAgg[customer] = { customer_name: customer, overall_output: 0, total_schedule: 0 };
            }
            customerAgg[customer].overall_output += totalOutput;
            customerAgg[customer].total_schedule += schedule;
        });

        const aggregatedTrendData = Object.values(customerAgg).map(item => ({
            customer_name: item.customer_name,
            overall_output: item.overall_output,
            percentage_input: item.total_schedule > 0 ? (item.overall_output / item.total_schedule) * 100 : 0
        }));

        console.log("Aggregated customer trend data to send to server:", aggregatedTrendData);
        const result = await makeApiCall('/upload_customer_daily_trend', 'POST', {
            month_key: monthKey,
            customer_daily_trend_data: dataRows,
            aggregated_trend_data: aggregatedTrendData
        });

        if (result && result.status === 'success') {
            alert(result.message);
            console.log("Customer daily trend data uploaded successfully. Fetching updated dashboard data...");
            await fetchDashboardData(currentDateKey);
        }
    }

    function renderCustomerDailyOutputChart(dailyOutputData) {
        const ctx = document.getElementById('customer-daily-output-chart').getContext('2d');

        if (customerDrilldownChart) {
            customerDrilldownChart.destroy();
        }

        const labels = Object.keys(dailyOutputData).sort((a, b) => new Date(a.split('-').reverse().join('-')) - new Date(b.split('-').reverse().join('-')));
        const data = labels.map(label => dailyOutputData[label]);

        const isDarkMode = document.body.getAttribute('data-theme') === 'dark';
        const textColor = isDarkMode ? '#ffffff' : getComputedStyle(document.documentElement).getPropertyValue('--text-color').trim();
        const gridColor = isDarkMode ? 'rgba(255, 255, 255, 0.15)' : 'rgba(0, 0, 0, 0.05)';

        customerDrilldownChart = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [{
                    label: 'Daily Output',
                    data: data,
                    backgroundColor: 'rgba(75, 192, 192, 0.6)',
                    borderColor: 'rgba(75, 192, 192, 1)',
                    borderWidth: 1
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: false
                    },
                    title: {
                        display: true,
                        text: 'Daily Production Output',
                        color: textColor,
                        font: { size: 16, weight: 'bold' }
                    }
                },
                scales: {
                    x: {
                        title: { display: true, text: 'Date', color: textColor },
                        ticks: { color: textColor },
                        grid: { color: gridColor }
                    },
                    y: {
                        title: { display: true, text: 'Output Quantity', color: textColor },
                        ticks: { color: textColor },
                        grid: { color: gridColor }
                    }
                }
            }
        });
    }

    function showCustomerDrilldown(customerName) {
        const tbody = document.getElementById('drilldown-table-body');
        if (!tbody) return;
        document.getElementById('drilldown-title').textContent = `${customerName} PRODUCTION DETAIL`;
        tbody.innerHTML = '';

        console.log(`Showing drilldown for customer: ${customerName}`);
        const details = customerDailyTrendData.filter(row => getExcelValue(row, ['Customer Name', 'Customer']) === customerName);
        const dateCols = details.length > 0 ? Object.keys(details[0]).filter(isDateColumn) : [];
        
        const dailyOutputMap = {}; // To aggregate daily output for the chart

        details.forEach(row => {
            let rowOutput = 0; // Sum of all daily outputs for this part
            dateCols.forEach(col => {
                const dailyQty = parseFloat(String(row[col]).replace(/,/g, '')) || 0;
                rowOutput += dailyQty;
                // Aggregate for chart
                if (dailyOutputMap[col]) {
                    dailyOutputMap[col] += dailyQty;
                } else {
                    dailyOutputMap[col] = dailyQty;
                }
            });
            const schedule = parseFloat(getExcelValue(row, ['Schedule', 'Plan Qty', 'Qty'], 0)) || 0;
            const pct = schedule > 0 ? (rowOutput / schedule) * 100 : 0;

            const tr = document.createElement('tr');
            const partNo = getExcelValue(row, ['Part No', 'Part_No', 'Part Number', 'FG No', 'FG_No']);
            const plant = getExcelValue(row, ['Plant', 'Unit']);
            
            const pctColor = pct >= 100 ? 'var(--success-color)' : (pct < 80 ? 'var(--error-color)' : 'var(--accent-color-1)');
            
            console.log(`  Part No: ${partNo}, Plant: ${plant}, Schedule: ${schedule}, Output: ${rowOutput}, Percentage: ${pct.toFixed(1)}%`);
            tr.innerHTML = `<td>${partNo}</td><td>${plant}</td><td>${formatValue(schedule)}</td><td>${formatValue(rowOutput)}</td><td style="font-weight:700; color:${pctColor}">${formatValue(pct, true, 1)}%</td>`;
            tbody.appendChild(tr);
        });
        openModal('customer-drilldown-modal');
        renderCustomerDailyOutputChart(dailyOutputMap); // Render the chart
    }

    /** Opens and populates the Partwise Output modal table. */
    function showPartwiseOutput() {
        console.log("Opening Partwise Output view...");
        const searchInput = document.getElementById('partwise-search-input');
        if (searchInput) {
            searchInput.value = '';
            searchInput.style.width = '0';
            searchInput.style.opacity = '0';
            searchInput.style.pointerEvents = 'none';
        }

        const tbody = document.getElementById('partwise-table-body');
        const tfoot = document.getElementById('partwise-table-foot');
        tbody.innerHTML = '';
        if (tfoot) tfoot.innerHTML = '';
        
        const data = Array.isArray(customerDailyTrendData) ? customerDailyTrendData : [];
        console.log("Data for Partwise Output modal (customerDailyTrendData):", data); // Check this log

        if (data.length === 0) {
            tbody.innerHTML = '<tr><td colspan="4" style="text-align: center; color: var(--warning-color); padding: 20px;">No detailed data found. Please upload a detailed production Excel file.</td></tr>';
            openModal('partwise-modal');
            return;
        }
        
        // Define robust aliases for Part No
        const partNoKeyAliases = ['Part_No', 'Part No', 'Part Number', 'FG No', 'FG_No', 'Material', 'Item No', 'PartNo'];

        let totalPctSum = 0;
        let rowCount = 0;

        data.forEach(row => {
            const customer = getExcelValue(row, ['Customer Name', 'Customer', 'CustomerName']);
            const partNo = getExcelValue(row, partNoKeyAliases);
            const schedule = parseFloat(getExcelValue(row, ['Schedule', 'Plan Qty', 'Qty'], 0)) || 0;
            
            // Use robust date column identification to sum output
            const dateCols = Object.keys(row).filter(isDateColumn);
            let totalOutput = 0;
            dateCols.forEach(col => {
                const val = parseFloat(String(row[col]).replace(/,/g, '')) || 0;
                totalOutput += val;
            });
            
            const pct = schedule > 0 ? (totalOutput / schedule) * 100 : 0;

            totalPctSum += pct;
            rowCount++;

            const pctColor = pct >= 100 ? 'var(--success-color)' : (pct < 80 ? 'var(--error-color)' : 'var(--accent-color-1)');

            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>${customer}</td>
                <td style="font-weight:600;">${partNo}</td>
                <td>${formatValue(schedule)}</td>
                <td style="font-weight:700; color:${pctColor}">${formatValue(pct, true, 1)}%</td>
            `;
            tbody.appendChild(tr);
        });

        // Add Monthly Average Footer
        if (rowCount > 0 && tfoot) {
            const avgPct = totalPctSum / rowCount;
            const footerTr = document.createElement('tr');
            footerTr.style.backgroundColor = 'var(--secondary-bg)';
            footerTr.style.borderTop = '2px solid var(--panel-border-color)';
            footerTr.innerHTML = `
                <td colspan="2" style="font-weight:800; text-align:right; padding: 12px; color:var(--text-color);">MONTHLY TOTAL AVERAGE:</td>
                <td></td>
                <td style="font-weight:800; color:var(--accent-color-1); font-size:1.1em; padding: 12px;">${formatValue(avgPct, true, 1)}%</td>
            `;
            tfoot.appendChild(footerTr);
        }

        openModal('partwise-modal');
    }

    async function handlePartwiseFileSelect(event) {
        const file = event.target.files[0];
        if (!file) return;
        try {
            const data = await readExcelFile(file);
            await processCustomerDetailFileData(data); // Reuses the existing robust processor
            showPartwiseOutput(); // Refresh view
        } catch (error) {
            alert(`Error: ${error.message}`);
        } finally {
            event.target.value = '';
        }
    }

    function exportPartwiseToExcel() {
        if (!customerDailyTrendData || customerDailyTrendData.length === 0) {
            alert("No data available to export.");
            return;
        }
        const ws = XLSX.utils.json_to_sheet(customerDailyTrendData);
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, ws, "Detailed Partwise Output");
        XLSX.writeFile(wb, `Detailed_Partwise_Output_${currentDateKey}.xlsx`);
    }
    
    function removeTrendItem(index) {
        const itemToRemove = document.querySelector(`.trend-item-entry[data-index="${index}"]`);
        if (itemToRemove) {
            itemToRemove.remove();
            document.querySelectorAll('#trend-data-list .trend-item-entry').forEach((item, newIndex) => {
                item.setAttribute('data-index', newIndex);
            });
            document.getElementById('trend-update-modal').dataset.isDirty = 'true'; // Mark as dirty
        }
    }

    function addChartTrendItem(item = {}) {
        const listContainer = document.getElementById('chart-trend-data-list');
        const index = listContainer.querySelectorAll('.chart-trend-item-entry').length;
        
        const div = document.createElement('div');
        div.className = 'chart-trend-item-entry';
        div.setAttribute('data-index', index);

        // Helper to create an input field with a label
        const createField = (name, label, type = 'number', value = 0, step = 'any') => {
            const fieldDiv = document.createElement('div');
            // A simple structure for each field in the grid
            fieldDiv.innerHTML = `
                <label for="${name}-${index}" style="font-size: 0.8em; display: block; margin-bottom: 3px; font-weight: 500;">${label}</label>
                <input type="${type}" id="${name}-${index}" name="${name}" class="modal-input" value="${value}" ${type === 'number' ? `step="${step}"` : ''}>
            `;
            return fieldDiv;
        };

        // Helper for section header
        const createHeader = (text) => {
            const header = document.createElement('div');
            header.className = 'chart-trend-section-header';
            header.textContent = text;
            return header;
        };

        const grid = document.createElement('div');
        grid.className = 'chart-trend-grid';

        const dateValue = item.date || '';

        grid.appendChild(createField('date', 'Date', 'date', dateValue));
        
        grid.appendChild(createHeader('LV PRODUCTION VALUE'));
        grid.appendChild(createField('lv_production_value', 'Daily Value', 'number', item.lv_production_value || 0));
        grid.appendChild(createField('production_value_month', 'Monthly Total', 'number', item.production_value_month || 0));

        grid.appendChild(createHeader('MACHINE OUTPUT (DAILY)'));
        grid.appendChild(createField('auto_crimp_output', 'Auto Crimp', 'number', item.auto_crimp_output || 0));
        grid.appendChild(createField('semi_crimp_output', 'Semi Crimp', 'number', item.semi_crimp_output || 0));
        grid.appendChild(createField('soldering_output', 'Soldering', 'number', item.soldering_output || 0));
        
        grid.appendChild(createHeader('PRODUCTIVITY & SCHEDULE'));
        grid.appendChild(createField('productivity_value', 'Productivity %', 'number', item.productivity_value || 0));
        grid.appendChild(createField('schedule_average', 'Schedule Avg %', 'number', item.schedule_average || 0));
        
        grid.appendChild(createHeader('MACHINE CUTS AVERAGE'));
        grid.appendChild(createField('auto_crimp_avg', 'Auto Crimp Avg', 'number', item.auto_crimp_avg || 0));
        grid.appendChild(createField('semi_crimp_avg', 'Semi Crimp Avg', 'number', item.semi_crimp_avg || 0));
        grid.appendChild(createField('soldering_avg', 'Soldering Avg', 'number', item.soldering_avg || 0));
        
        grid.appendChild(createHeader('MSF BREAKDOWN (DAILY)'));
        grid.appendChild(createField('msf_p2_daily', 'MSF P2 (Daily)', 'number', item.msf_p2_daily || 0));
        grid.appendChild(createField('msf_p7_daily', 'MSF P7 (Daily)', 'number', item.msf_p7_daily || 0));
        
        grid.appendChild(createHeader('MSF BREAKDOWN (MONTHLY)'));
        grid.appendChild(createField('msf_p2', 'MSF P2 (Monthly)', 'number', item.msf_p2 || 0));
        grid.appendChild(createField('msf_p7', 'MSF P7 (Monthly)', 'number', item.msf_p7 || 0));
        
        grid.appendChild(createHeader('ASSEMBLY BREAKDOWN (DAILY)'));
        grid.appendChild(createField('assembly_p2_daily', 'Assembly P2 (Daily)', 'number', item.assembly_p2_daily || 0));
        grid.appendChild(createField('assembly_p7_daily', 'Assembly P7 (Daily)', 'number', item.assembly_p7_daily || 0));
        
        grid.appendChild(createHeader('ASSEMBLY BREAKDOWN (MONTHLY)'));
        grid.appendChild(createField('assembly_p2', 'Assembly P2 (Monthly)', 'number', item.assembly_p2 || 0));
        grid.appendChild(createField('assembly_p7', 'Assembly P7 (Monthly)', 'number', item.assembly_p7 || 0));

        grid.appendChild(createHeader('HEAD COUNT'));
        grid.appendChild(createField('head_count_p2', 'Head Count P2', 'number', item.head_count_p2 || 0));
        grid.appendChild(createField('head_count_p7', 'Head Count P7', 'number', item.head_count_p7 || 0));

        div.innerHTML = `
            <button type="button" class="control-btn chart-trend-duplicate-btn">DUPLICATE</button>
            <button type="button" class="control-btn chart-trend-remove-btn">REMOVE</button>
        `;
        div.appendChild(grid);
        
        listContainer.appendChild(div);
        document.getElementById('chart-trend-update-modal').dataset.isDirty = 'true';
    }

    function removeChartTrendItem(index) {
        const itemToRemove = document.querySelector(`.chart-trend-item-entry[data-index="${index}"]`);
        if (itemToRemove) {
            itemToRemove.remove();
            document.querySelectorAll('#chart-trend-data-list .chart-trend-item-entry').forEach((item, newIndex) => item.setAttribute('data-index', newIndex));
            document.getElementById('chart-trend-update-modal').dataset.isDirty = 'true';
        }
    }
    
    window.removeTrendItem = removeTrendItem; 
    window.removeChartTrendItem = removeChartTrendItem;

    function getFormData(formId) {
        const form = document.getElementById(formId);
        const data = {};
        form.querySelectorAll('.modal-input').forEach(input => {
            data[input.id || input.name] = input.type === 'number' ? (parseFloat(input.value) || 0) : input.value;
        });
        return data;
    }
    
    function downloadDailyTemplate() {
        const headers = [
            'LV Production Value', 'Produced Qty', 'Productivity Value', 'Schedule Average',
            'Input MH MSF', 'Input MH ASSY', 'Output MH MSF', 'Output MH ASSY',
            'Auto Crimp Output', 'Semi Crimp Output', 'Soldering Output',
            'Auto Crimp A', 'Auto Crimp B', 'Auto Crimp C',
            'Semi Crimp A', 'Semi Crimp B', 'Semi Crimp C',
            'Soldering A', 'Soldering B', 'Soldering C',
            'MSF P2 Daily', 'MSF P7 Daily', 'Assembly P2 Daily', 'Assembly P7 Daily',
            'M Total MSF P2', 'M Total MSF P7', 'M Total Assembly P2', 'M Total Assembly P7',
            'Head Count P2', 'Head Count P7'
        ];
        const ws = XLSX.utils.aoa_to_sheet([headers]);
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, ws, "Daily Template");
        XLSX.writeFile(wb, "Daily_Update_Format.xlsx");
    }

    function downloadTrendTemplate() {
        const headers = ['Customer Name', 'Overall Output', 'Percentage Input'];
        const ws = XLSX.utils.aoa_to_sheet([headers]);
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, ws, "Trend Template");
        XLSX.writeFile(wb, "Trend_Update_Format.xlsx");
    }

    function updateModalEfficiency() {
        const inMSF = parseFloat(document.getElementById('input_man_hours_msf')?.value) || 0;
        const outMSF = parseFloat(document.getElementById('output_man_hours_msf')?.value) || 0;
        const inAssy = parseFloat(document.getElementById('input_man_hours_assy')?.value) || 0;
        const outAssy = parseFloat(document.getElementById('output_man_hours_assy')?.value) || 0;

        const msfTarget = document.getElementById('msf_efficiency_modal');
        if (msfTarget) {
            msfTarget.value = (inMSF > 0 ? (outMSF / inMSF) * 100 : 0).toFixed(1) + '%';
        }

        const assyTarget = document.getElementById('assy_efficiency_modal');
        if (assyTarget) {
            assyTarget.value = (inAssy > 0 ? (outAssy / inAssy) * 100 : 0).toFixed(1) + '%';
        }
    }

    function populateDailyForm(data) {
        if (!data || !data.daily_values) return;
        
        const dv = data.daily_values;
        const sb = data.shift_breakdown || {};
        const bt = data.breakdown_time || {};
        const mt = data.monthly_totals || {};
        const hc = data.head_count || {};

        document.getElementById('lv_production_value').value = dv.lv_production_value || 0;
        document.getElementById('produced_qty_daily').value = dv.produced_qty_daily || 0;
        document.getElementById('productivity_value').value = dv.productivity_value || 0;
        document.getElementById('schedule_average').value = dv.schedule_average || 0;

        document.getElementById('input_man_hours_msf').value = dv.input_man_hours_msf || 0;
        document.getElementById('input_man_hours_assy').value = dv.input_man_hours_assy || 0;
        document.getElementById('output_man_hours_msf').value = dv.output_man_hours_msf || 0;
        document.getElementById('output_man_hours_assy').value = dv.output_man_hours_assy || 0;
        document.getElementById('production_value_month').value = mt.production_value_month || 0;
        document.getElementById('head_count_p2').value = hc.plant_2 || 0;
        document.getElementById('head_count_p7').value = hc.plant_7 || 0;
        document.getElementById('auto_crimp_output').value = mt.auto_crimp_output || 0;
        document.getElementById('semi_crimp_output').value = mt.semi_crimp_output || 0;
        document.getElementById('soldering_output').value = mt.soldering_output || 0;
        
        document.getElementById('auto_crimp_shift_a').value = (sb.auto_crimp || {}).shift_a || 0;
        document.getElementById('auto_crimp_shift_b').value = (sb.auto_crimp || {}).shift_b || 0;
        document.getElementById('auto_crimp_shift_c').value = (sb.auto_crimp || {}).shift_c || 0;
        document.getElementById('semi_crimp_shift_a').value = (sb.semi_crimp || {}).shift_a || 0;
        document.getElementById('semi_crimp_shift_b').value = (sb.semi_crimp || {}).shift_b || 0;
        document.getElementById('semi_crimp_shift_c').value = (sb.semi_crimp || {}).shift_c || 0;
        document.getElementById('soldering_shift_a').value = (sb.soldering || {}).shift_a || 0;
        document.getElementById('soldering_shift_b').value = (sb.soldering || {}).shift_b || 0;
        document.getElementById('soldering_shift_c').value = (sb.soldering || {}).shift_c || 0;

        document.getElementById('msf_plant_2').value = bt.msf_plant_2 || 0;
        document.getElementById('msf_plant_7').value = bt.msf_plant_7 || 0;
        document.getElementById('assembly_plant_2').value = bt.assembly_plant_2 || 0;
        document.getElementById('assembly_plant_7').value = bt.assembly_plant_7 || 0;
        
        document.getElementById('m_total_msf_p2').value = bt.m_total_msf_p2 || 0;
        document.getElementById('m_total_msf_p7').value = bt.m_total_msf_p7 || 0;
        document.getElementById('m_total_assembly_p2').value = bt.m_total_assembly_p2 || 0;
        document.getElementById('m_total_assembly_p7').value = bt.m_total_assembly_p7 || 0;
    }

    async function processDailyFileData(dataRows) {
        if (dataRows.length === 0) {
            throw new Error("The Excel file is empty or missing data.");
        }
        
        const dataRow = dataRows[0]; 
        
        // Helper to find value by multiple possible keys (case-insensitive)
        const getVal = (keys) => {
            if (!Array.isArray(keys)) keys = [keys];
            const rowKeys = Object.keys(dataRow);
            for (const searchKey of keys) {
                const normalize = k => k.toLowerCase().trim().replace(/_/g, ' ').replace(/\s+/g, ' ');
                const target = normalize(searchKey);
                const foundKey = rowKeys.find(k => normalize(k) === target);
                if (foundKey !== undefined) return dataRow[foundKey];
            }
            return 0;
        };

        // Helper to calculate average from raw values
        const calcAvg = (a, b, c) => {
            const clean = (v) => parseFloat(String(v).replace(/,/g, '')) || 0;
            const valA = clean(a), valB = clean(b), valC = clean(c);
            if (valC === 0) {
                return (valA + valB) / 2;
            }
            return (valA + valB + valC) / 3;
        };

        const ac_a = getVal('Auto Crimp A'), ac_b = getVal('Auto Crimp B'), ac_c = getVal('Auto Crimp C');
        const sc_a = getVal('Semi Crimp A'), sc_b = getVal('Semi Crimp B'), sc_c = getVal('Semi Crimp C');
        const sol_a = getVal('Soldering A'), sol_b = getVal('Soldering B'), sol_c = getVal('Soldering C');

        const payload = { 
            date: currentDateKey,
            daily: {
                daily_values: {
                    lv_production_value: getVal(['LV Production Value', 'Production Value', 'LV Production']),
                    produced_qty_daily: getVal(['Produced Qty', 'Total Produced Qty', 'Qty Daily']),
                    productivity_value: getVal(['Productivity Value', 'Productivity', 'Productivity %']),
                    schedule_average: getVal(['Schedule Average', 'Schedule Avg', 'Schedule %']),
                    input_man_hours_msf: getVal(['Input MH MSF', 'Input Manhours MSF', 'Input Man Hours MSF']),
                    input_man_hours_assy: getVal(['Input MH ASSY', 'Input Manhours ASSY', 'Input Man Hours ASSY']),
                    output_man_hours_msf: getVal(['Output MH MSF', 'Output Manhours MSF', 'Output Man Hours MSF']),
                    output_man_hours_assy: getVal(['Output MH ASSY', 'Output Manhours ASSY', 'Output Man Hours ASSY'])
                },
                // Use existing monthly totals as fallback if not in the daily update file
                monthly_totals: { 
                    auto_crimp_output: getVal('Auto Crimp Output') || todayData.monthly_totals?.auto_crimp_output || 0, 
                    semi_crimp_output: getVal('Semi Crimp Output') || todayData.monthly_totals?.semi_crimp_output || 0, 
                    soldering_output: getVal('Soldering Output') || todayData.monthly_totals?.soldering_output || 0
                },
                shift_breakdown: {
                    auto_crimp: { shift_a: ac_a, shift_b: ac_b, shift_c: ac_c },
                    semi_crimp: { shift_a: sc_a, shift_b: sc_b, shift_c: sc_c },
                    soldering: { shift_a: sol_a, shift_b: sol_b, shift_c: sol_c }
                },
                cuts_averages: { 
                    auto_crimp_average: calcAvg(ac_a, ac_b, ac_c), 
                    semi_crimp_average: calcAvg(sc_a, sc_b, sc_c), 
                    soldering_average: calcAvg(sol_a, sol_b, sol_c)
                },
                breakdown_time: {
                    msf_plant_2: getVal('MSF P2 Daily'),
                    msf_plant_7: getVal('MSF P7 Daily'),
                    assembly_plant_2: getVal('Assembly P2 Daily'),
                    assembly_plant_7: getVal('Assembly P7 Daily'),
                    m_total_msf_p2: getVal('M Total MSF P2'),
                    m_total_msf_p7: getVal('M Total MSF P7'),
                    m_total_assembly_p2: getVal('M Total Assembly P2'),
                    m_total_assembly_p7: getVal('M Total Assembly P7')
                },
                head_count: {
                    plant_2: getVal('Head Count P2'),
                    plant_7: getVal('Head Count P7')
                }
            }
        }; 

        populateDailyForm(payload.daily);

        const result = await makeApiCall(`/data/${currentDateKey}`, 'PUT', payload);
        if (result && result.status === 'success') {
            await fetchDashboardData(currentDateKey);
            document.getElementById('daily-upload-status').textContent = `✅ Uploaded and Saved: ${result.message}`;
            closeModal('daily-update-modal');
        } else {
            throw new Error(result.message || 'API failed to save daily data.');
        }
    }

    async function processTrendFileData(dataRows) {
        const monthKey = getMonthYearKey(currentDateKey); 
        
        // More robust, case-insensitive key getter with aliases
        const getVal = (row, keys) => {
            if (!Array.isArray(keys)) keys = [keys];
            const rowKeys = Object.keys(row);
            for (const searchKey of keys) {
                const normalize = k => String(k).toLowerCase().trim().replace(/_/g, ' ').replace(/\s+/g, ' ');
                const target = normalize(searchKey);
                const foundKey = rowKeys.find(k => normalize(k) === target);
                if (foundKey !== undefined && row[foundKey] !== null) {
                    return row[foundKey];
                }
            }
            return 0; // Return 0 if no key is found or value is null
        };

        const trendData = dataRows.map(row => {
            let pct = getVal(row, ['Percentage Input', 'Output %', 'Output(%)', 'Percentage']);
            // Fix: Excel stores percentages as decimals (0.98). Convert to 0-100 scale if <= 2.
            if (typeof pct === 'number' && pct <= 2.0 && pct !== 0) {
                pct = pct * 100;
            }
            return {
                customer_name: getVal(row, ['Customer Name', 'Customer', 'Name']),
                overall_output: getVal(row, ['Overall Output', 'Schedule']),
                percentage_input: pct,
            };
        });
        
        const listContainer = document.getElementById('trend-data-list');
        listContainer.innerHTML = '<div class="section-title">Customer Breakdown List</div>';
        trendData.forEach((item, index) => {
            listContainer.appendChild(createTrendItem(item, index));
        });

        const result = await makeApiCall(`/trend/bulk_update/${monthKey}`, 'PUT', { trend_data: trendData });
        if (result && result.status === 'success') {
            await fetchDashboardData(currentDateKey); 
            document.getElementById('trend-upload-status').textContent = `✅ Uploaded and Saved: ${result.message}`;
            closeModal('trend-update-modal');
        } else {
            throw new Error(result.message || 'API failed to save trend data.');
        }
    }
    
    // --- CORRECTED: CHART TREND FILE PROCESSOR ---
    async function processChartTrendFileData(dataRows) {
        if (dataRows.length === 0) {
            throw new Error("The Excel file is empty or missing data.");
        }
        
        // Map common header variations to expected keys, including multiple aliases for date
        const standardKeyMap = {
            'date': 'date', 'month': 'date', 'period': 'date', 'monthly date': 'date', 'mth': 'date',
            'lv production value': 'lv_production_value', 'production value': 'lv_production_value', 'lv production': 'lv_production_value',
            'auto crimp output': 'auto_crimp_output', 'auto crimp daily': 'auto_crimp_output',
            'semi crimp output': 'semi_crimp_output', 'semi crimp daily': 'semi_crimp_output',
            'soldering output': 'soldering_output', 'soldering daily': 'soldering_output',
            'production value month': 'production_value_month', 'monthly production value': 'production_value_month', 'production value (month)': 'production_value_month',
            'msf p2 (monthly total)': 'msf_p2', 'msf p2': 'msf_p2', 'msf p2 monthly': 'msf_p2', 'msf p2 total': 'msf_p2',
            'msf p7 (monthly total)': 'msf_p7', 'msf p7': 'msf_p7', 'msf p7 monthly': 'msf_p7', 'msf p7 total': 'msf_p7',
            'assembly p2 (monthly total)': 'assembly_p2', 'assembly p2': 'assembly_p2', 'assembly p2 monthly': 'assembly_p2', 'assembly p2 total': 'assembly_p2',
            'assembly p7 (monthly total)': 'assembly_p7', 'assembly p7': 'assembly_p7', 'assembly p7 monthly': 'assembly_p7', 'assembly p7 total': 'assembly_p7',
            'msf p2 daily': 'msf_p2_daily',
            'msf p7 daily': 'msf_p7_daily',
            'assembly p2 daily': 'assembly_p2_daily',
            'assembly p7 daily': 'assembly_p7_daily',
            'auto crimp avg': 'auto_crimp_avg', 'auto crimp average': 'auto_crimp_avg', 'auto crimp': 'auto_crimp_avg',
            'semi crimp avg': 'semi_crimp_avg', 'semi crimp average': 'semi_crimp_avg', 'semi crimp': 'semi_crimp_avg',
            'soldering avg': 'soldering_avg', 'soldering average': 'soldering_avg', 'soldering': 'soldering_avg',
            'productivity value': 'productivity_value', 'productivity': 'productivity_value', 'productivity %': 'productivity_value',
            'schedule average': 'schedule_average', 'schedule avg': 'schedule_average', 'schedule %': 'schedule_average',
            'head count p2': 'head_count_p2', 'headcount p2': 'head_count_p2', 'hc p2': 'head_count_p2',
            'head count p7': 'head_count_p7', 'headcount p7': 'head_count_p7', 'hc p7': 'head_count_p7'
        };
        
        const chartTrendData = dataRows.map(row => {
            const newPoint = {};
            Object.keys(row).forEach(key => {
                // Normalize key by lowercasing, replacing underscores with spaces, and trimming
                const lowerKey = key.toLowerCase().replace(/_/g, ' ').trim(); 
                // Also try removing parentheses for looser matching
                const noParensKey = lowerKey.replace(/[()]/g, '').trim();
                
                const standardizedKey = standardKeyMap[lowerKey] || standardKeyMap[noParensKey];
                
                if (standardizedKey) {
                    let value = row[key];
                    
                    if (standardizedKey !== 'date') {
                        // Ensure numeric values are parsed correctly (handle strings with commas/symbols)
                        if (typeof value === 'string') {
                            value = value.replace(/[^0-9.-]/g, '');
                        }
                        value = parseFloat(value) || 0; 
                    }
                    newPoint[standardizedKey] = value;
                }
            });
            
            // --- Date Conversion Logic ---
            if (newPoint.date) {
                const dateValue = newPoint.date;
                
                if (typeof dateValue === 'number') {
                    // Excel numeric date to JavaScript date string ('YYYY-MM-DD')
                    // This formula handles the 1900 Excel date system (1/1/1900 is day 1).
                    const excelEpoch = new Date(Date.UTC(0, 0, dateValue - 1));
                    newPoint.date = excelEpoch.toISOString().split('T')[0];
                } else {
                    // Standard date string to 'YYYY-MM-DD'
                    // Use a more lenient date parsing, then format it.
                    const parsedDate = new Date(dateValue);
                    if (!isNaN(parsedDate.getTime())) {
                         newPoint.date = formatDate(parsedDate);
                    } else {
                         newPoint.date = null; // Mark invalid date
                    }
                }
            } else {
                newPoint.date = null; // No date key found in the row
            }
            
            // Return the structured object for the chart trend
            return {
                date: newPoint.date,
                lv_production_value: newPoint.lv_production_value || 0,
                auto_crimp_output: newPoint.auto_crimp_output || 0,
                semi_crimp_output: newPoint.semi_crimp_output || 0,
                soldering_output: newPoint.soldering_output || 0,
                production_value_month: newPoint.production_value_month || 0,
                msf_p2: newPoint.msf_p2 || 0,
                msf_p7: newPoint.msf_p7 || 0,
                assembly_p2: newPoint.assembly_p2 || 0,
                assembly_p7: newPoint.assembly_p7 || 0,
                msf_p2_daily: newPoint.msf_p2_daily || 0,
                msf_p7_daily: newPoint.msf_p7_daily || 0,
                assembly_p2_daily: newPoint.assembly_p2_daily || 0,
                assembly_p7_daily: newPoint.assembly_p7_daily || 0,
                auto_crimp_avg: newPoint.auto_crimp_avg || 0,
                semi_crimp_avg: newPoint.semi_crimp_avg || 0,
                soldering_avg: newPoint.soldering_avg || 0,
                productivity_value: newPoint.productivity_value || 0,
                schedule_average: newPoint.schedule_average || 0,
                head_count_p2: newPoint.head_count_p2 || 0,
                head_count_p7: newPoint.head_count_p7 || 0
            };
        }).filter(d => d.date); // Filter out rows without a valid date

        if (chartTrendData.length === 0) {
            throw new Error("No valid chart trend data points found after processing the Excel file. Check the 'Date' column.");
        }
        
        // Call the mock API to save the bulk trend data
        const result = await makeApiCall(`/trend_chart_data/bulk_update`, 'PUT', { trend_data: chartTrendData });
        if (result && result.status === 'success') {
            await fetchDashboardData(currentDateKey);
            document.getElementById('chart-trend-upload-status').textContent = `✅ Uploaded and Saved: ${result.message}`;
            closeModal('chart-trend-update-modal');
        } else {
            throw new Error(result.message || 'API failed to save chart trend data.');
        }
    }


    async function handleFileSelect(event, action) {
        const file = event.target.files[0];
        const statusElement = action === 'daily' ? document.getElementById('daily-upload-status') : document.getElementById('trend-upload-status');
        
        if (!file) {
            statusElement.textContent = 'No file selected.';
            return;
        }

        statusElement.textContent = 'Processing file...';

        try {
            const data = await readExcelFile(file);
            
            if (action === 'daily') {
                await processDailyFileData(data);
            } else if (action === 'trend') {
                await processTrendFileData(data);
            }
            
        } catch (error) {
            statusElement.textContent = `❌ Error: ${error.message}`;
            console.error('File Upload/Process Error:', error);
        }
    }

    // NEW: Handle Customer Trend File Select
    async function handleCustomerTrendFileSelect(event) {
        const file = event.target.files[0];
        const statusElement = document.getElementById('upload-status'); // Use a general status for now
        
        if (!file) {
            statusElement.textContent = 'No file selected.';
            return;
        }

        statusElement.textContent = 'Processing customer trend file...';

        try {
            const data = await readExcelFile(file);
            await processCustomerTrendFileData(data);
            statusElement.textContent = 'Customer trend file processed successfully.';
        } catch (error) {
            statusElement.textContent = `❌ Error: ${error.message}`;
            console.error('File Upload/Process Error:', error);
        }
    }
    
    // --- NEW: Chart Trend File Handler ---
    async function handleChartTrendFileSelect(event) {
        const file = event.target.files[0];
        const statusElement = document.getElementById('chart-trend-upload-status');
        
        if (!file) {
            statusElement.textContent = 'No file selected.';
            return;
        }

        statusElement.textContent = 'Processing file...';

        try {
            const data = await readExcelFile(file);
            await processChartTrendFileData(data);
        } catch (error) {
            statusElement.textContent = `❌ Error: ${error.message}`;
            console.error('Chart Trend File Upload/Process Error:', error);
        }
    }
    // --- END NEW FILE HANDLERS ---

    async function saveDailyUpdate(event) {
        event.preventDefault();
        
        const formData = getFormData('daily-update-form');
        
        // Calculate Cuts Averages (Average Qty per Shift)
        const calcAvg = (a, b, c) => {
            const clean = (v) => parseFloat(String(v).replace(/,/g, '')) || 0;
            const valA = clean(a), valB = clean(b), valC = clean(c);
            if (valC === 0) {
                return (valA + valB) / 2;
            }
            return (valA + valB + valC) / 3;
        };
        
        const payload = {
            date: currentDateKey,
            daily: {
                daily_values: {
                    lv_production_value: formData.lv_production_value,
                    produced_qty_daily: formData.produced_qty_daily,
                    productivity_value: formData.productivity_value,
                    schedule_average: formData.schedule_average,
                    input_man_hours_msf: formData.input_man_hours_msf,
                    input_man_hours_assy: formData.input_man_hours_assy,
                    output_man_hours_msf: formData.output_man_hours_msf,
                    output_man_hours_assy: formData.output_man_hours_assy
                },
                // Use manual inputs for totals (allows override), or they will be auto-filled by shift listeners
                monthly_totals: {
                    auto_crimp_output: formData.auto_crimp_output,
                    semi_crimp_output: formData.semi_crimp_output,
                    soldering_output: formData.soldering_output,
                    production_value_month: formData.production_value_month
                }, 
                shift_breakdown: {
                    auto_crimp: { shift_a: formData.auto_crimp_shift_a, shift_b: formData.auto_crimp_shift_b, shift_c: formData.auto_crimp_shift_c },
                    semi_crimp: { shift_a: formData.semi_crimp_shift_a, shift_b: formData.semi_crimp_shift_b, shift_c: formData.semi_crimp_shift_c },
                    soldering: { shift_a: formData.soldering_shift_a, shift_b: formData.soldering_shift_b, shift_c: formData.soldering_shift_c }
                },
                cuts_averages: {
                    auto_crimp_average: calcAvg(formData.auto_crimp_shift_a, formData.auto_crimp_shift_b, formData.auto_crimp_shift_c),
                    semi_crimp_average: calcAvg(formData.semi_crimp_shift_a, formData.semi_crimp_shift_b, formData.semi_crimp_shift_c),
                    soldering_average: calcAvg(formData.soldering_shift_a, formData.soldering_shift_b, formData.soldering_shift_c)
                }, 
                breakdown_time: {
                    msf_plant_2: formData.msf_plant_2,
                    msf_plant_7: formData.msf_plant_7,
                    assembly_plant_2: formData.assembly_plant_2,
                    assembly_plant_7: formData.assembly_plant_7,
                    m_total_msf_p2: formData.m_total_msf_p2,
                    m_total_msf_p7: formData.m_total_msf_p7,
                    m_total_assembly_p2: formData.m_total_assembly_p2,
                    m_total_assembly_p7: formData.m_total_assembly_p7,
                    msf_p2_daily: formData.msf_plant_2,
                    msf_p7_daily: formData.msf_plant_7,
                    assembly_p2_daily: formData.assembly_plant_2,
                    assembly_p7_daily: formData.assembly_plant_7
                },
                head_count: {
                    plant_2: formData.head_count_p2,
                    plant_7: formData.head_count_p7
                }
            }
        };
        
        try {
            const result = await makeApiCall(`/data/${currentDateKey}`, 'PUT', payload);
            if (result && result.status === 'success') {
                alert(`Daily data saved successfully for ${currentDateKey}!`);
                clearDraft(DRAFT_DAILY_KEY);
                await fetchDashboardData(currentDateKey);
                closeModal('daily-update-modal');
            } else {
                alert(`Error saving daily data: ${result.message}`);
            }
        } catch (error) {
            console.error('Save Daily Error:', error);
            alert('An unexpected error occurred while saving daily data.');
        }
    }
    
    async function saveTrendUpdate(event) {
        event.preventDefault();

        const listContainer = document.getElementById('trend-data-list');
        const trendData = Array.from(listContainer.querySelectorAll('.trend-item-entry')).map(item => {
            const inputs = item.querySelectorAll('input');
            return {
                customer_name: inputs[0].value,
                overall_output: parseFloat(inputs[1].value) || 0,
                percentage_input: parseFloat(inputs[2].value) || 0
            };
        });

        const monthKey = getMonthYearKey(currentDateKey);

        try {
            const result = await makeApiCall(`/trend/bulk_update/${monthKey}`, 'PUT', { trend_data: trendData });
            if (result && result.status === 'success') {
                alert(`Trend data saved successfully for ${monthKey}!`);
                clearDraft(DRAFT_TREND_KEY);
                await fetchDashboardData(currentDateKey);
                closeModal('trend-update-modal');
            } else {
                alert(`Error saving trend data: ${result.message}`);
            }
        } catch (error) {
            console.error('Save Trend Error:', error);
            alert('An unexpected error occurred while saving trend data.');
        }
    }
    
    async function saveChartTrendUpdate(event) {
        event.preventDefault();

        const listContainer = document.getElementById('chart-trend-data-list');
        const trendData = Array.from(listContainer.querySelectorAll('.chart-trend-item-entry')).map(item => {
            const inputs = item.querySelectorAll('input');
            // Helper to get value by name from the inputs NodeList
            const getVal = (name) => {
                const input = Array.from(inputs).find(i => i.name === name);
                return input ? (input.type === 'number' ? (parseFloat(input.value) || 0) : input.value) : 0;
            };

            return {
                date: getVal('date'),
                lv_production_value: getVal('lv_production_value'),
                auto_crimp_output: getVal('auto_crimp_output'),
                semi_crimp_output: getVal('semi_crimp_output'),
                soldering_output: getVal('soldering_output'),
                production_value_month: getVal('production_value_month'),
                productivity_value: getVal('productivity_value'),
                schedule_average: getVal('schedule_average'),
                auto_crimp_avg: getVal('auto_crimp_avg'),
                semi_crimp_avg: getVal('semi_crimp_avg'),
                soldering_avg: getVal('soldering_avg'),
                msf_p2: getVal('msf_p2'),
                msf_p7: getVal('msf_p7'),
                assembly_p2: getVal('assembly_p2'),
                assembly_p7: getVal('assembly_p7'),
                msf_p2_daily: getVal('msf_p2_daily'),
                msf_p7_daily: getVal('msf_p7_daily'),
                assembly_p2_daily: getVal('assembly_p2_daily'),
                assembly_p7_daily: getVal('assembly_p7_daily'),
                head_count_p2: getVal('head_count_p2'),
                head_count_p7: getVal('head_count_p7')
            };
        }).filter(item => item.date); // Ensure date is present

        // Reuse the bulk update endpoint logic
        await processChartTrendFileData(trendData); // This function already handles the API call and UI update
    }

    async function handlePasswordChange(event) {
        event.preventDefault();
        
        const currentInput = document.getElementById('current-password-input').value;
        const newInput = document.getElementById('new-password-input').value;

        if (currentInput !== currentPassword) {
            alert('Error: Current password is incorrect.');
            return;
        }

        if (newInput.length < 5) {
            alert('Error: New password must be at least 5 characters.');
            return;
        }

        currentPassword = newInput;
        safeStorageSet(PASSWORD_KEY, newInput);
        alert('Password changed successfully!');
        closeModal('password-modal');
    }
    
    // --- NEW: AUTHENTICATION HANDLER ---
    async function handleAuthSuccess(actionType) {
        closeModal('password-prompt-modal');
        // Clear the password input and error message
        document.getElementById('auth-password-input').value = '';
        document.getElementById('auth-error-message').style.display = 'none';

        if (actionType === 'daily-update') {
            document.getElementById('daily-update-date-display').textContent = `(${formatDisplayDate(currentDateKey)})`;
            populateDailyForm(todayData);
            updateModalEfficiency();
            
            // --- NEW: PRE-FILL FROM YESTERDAY ---
            // If today's data is empty, pre-fill cumulative fields from yesterday's data.
            if (!todayData.daily_values && yesterdayData.daily_values) {
                console.log("Pre-filling form with yesterday's cumulative data.");
                
                const y_mt = yesterdayData.monthly_totals || {};
                const y_bt = yesterdayData.breakdown_time || {};
                const y_hc = yesterdayData.head_count || {};

                // Carry over monthly production value
                document.getElementById('production_value_month').value = y_mt.production_value_month || 0;
                
                // Carry over machine monthly totals
                document.getElementById('auto_crimp_output').value = y_mt.auto_crimp_output || 0;
                document.getElementById('semi_crimp_output').value = y_mt.semi_crimp_output || 0;
                document.getElementById('soldering_output').value = y_mt.soldering_output || 0;
                
                // Carry over head count
                document.getElementById('head_count_p2').value = y_hc.plant_2 || 0;
                document.getElementById('head_count_p7').value = y_hc.plant_7 || 0;
                
                // Carry over monthly breakdown totals
                document.getElementById('m_total_msf_p2').value = y_bt.m_total_msf_p2 || 0;
                document.getElementById('m_total_msf_p7').value = y_bt.m_total_msf_p7 || 0;
                document.getElementById('m_total_assembly_p2').value = y_bt.m_total_assembly_p2 || 0;
                document.getElementById('m_total_assembly_p7').value = y_bt.m_total_assembly_p7 || 0;
            }
            // --- END NEW FEATURE ---
            
            // Restore Draft if exists for current date
            const draftJson = safeStorageGet(DRAFT_DAILY_KEY);
            if (draftJson) {
                const draft = JSON.parse(draftJson);
                if (draft.date === currentDateKey) {
                    Object.keys(draft.data).forEach(key => {
                        const el = document.getElementById(key);
                        if (el) el.value = draft.data[key];
                    });
                    updateModalEfficiency();
                    document.getElementById('daily-update-modal').dataset.isDirty = 'true';
                    document.getElementById('daily-draft-indicator').style.display = 'inline';
                } else {
                    document.getElementById('daily-draft-indicator').style.display = 'none';
                }
            } else {
                document.getElementById('daily-draft-indicator').style.display = 'none';
            }
            openModal('daily-update-modal');
        } else if (actionType === 'trend-update') {
            document.getElementById('trend-update-month-display').textContent = `(${getMonthYearDisplay(currentDateKey)})`;
            
            const listContainer = document.getElementById('trend-data-list');
            listContainer.innerHTML = '<div class="section-title">Customer Breakdown List</div>';
            
            // Check for Draft first
            const draftJson = safeStorageGet(DRAFT_TREND_KEY);
            let dataToLoad = productionTrendData;
            let isDraft = false;

            if (draftJson) {
                const draft = JSON.parse(draftJson);
                if (draft.month === getMonthYearKey(currentDateKey)) {
                    dataToLoad = draft.data;
                    isDraft = true;
                    document.getElementById('trend-draft-indicator').style.display = 'inline';
                }
            }

            if (dataToLoad.length === 0) {
                 addTrendItem();
            } else {
                dataToLoad.forEach((item, index) => addTrendItem(item));
            }
            
            if (!isDraft) {
                document.getElementById('trend-draft-indicator').style.display = 'none';
            }
            // Reset dirty flag if loaded from DB (addTrendItem sets it to true)
            document.getElementById('trend-update-modal').dataset.isDirty = isDraft ? 'true' : 'false';
            openModal('trend-update-modal');
        } else if (actionType === 'chart-trend-update') { // NEW
            document.getElementById('chartTrendFileInput').value = '';
            document.getElementById('chart-trend-upload-status').textContent = '';
            
            const listContainer = document.getElementById('chart-trend-data-list');
            listContainer.innerHTML = '<div class="section-title"><i class="fa-solid fa-list"></i> Historical Data Points</div>';
            if (dailyTrendData.length === 0) {
                addChartTrendItem();
            } else {
                dailyTrendData.forEach(item => addChartTrendItem(item));
            }
            document.getElementById('chart-trend-update-modal').dataset.isDirty = 'false';
            openModal('chart-trend-update-modal');
        } else if (actionType === 'restore-backup') {
            await fetchBackups();
            openModal('restore-backup-modal');
        } else if (actionType === 'password-change') {
            document.getElementById('current-password-input').value = '';
            document.getElementById('new-password-input').value = '';
            openModal('password-modal');
        }
    }

    // --- BACKUP & RESTORE ---
    async function fetchBackups() {
        const list = document.getElementById('backup-list');
        list.innerHTML = '<div style="padding:20px; text-align:center;">Loading...</div>';
        try {
            const files = await makeApiCall('/backups', 'GET');
            list.innerHTML = '';
            if (!files || files.length === 0) {
                list.innerHTML = '<div style="padding:20px; text-align:center;">No backups found.</div>';
                return;
            }
            files.forEach(file => {
                const item = document.createElement('div');
                item.className = 'backup-item';
                item.innerHTML = `
                    <span><i class="fa-solid fa-file-zipper"></i> ${file}</span>
                    <button class="control-btn restore-btn" data-file="${file}">RESTORE</button>
                `;
                list.appendChild(item);
            });
            // Add listeners
            document.querySelectorAll('.restore-btn').forEach(btn => {
                btn.addEventListener('click', (e) => restoreBackup(e.target.dataset.file));
            });
        } catch (e) {
            list.innerHTML = `<div style="color:var(--error-color); padding:20px;">Error: ${e.message}</div>`;
        }
    }

    async function restoreBackup(filename) {
        if(!confirm(`Are you sure you want to restore from ${filename}? Current data will be overwritten.`)) return;
        
        try {
            const result = await makeApiCall(`/restore/${filename}`, 'POST');
            if(result.status === 'success') {
                alert('Restoration successful! The page will now reload.');
                location.reload();
            } else {
                alert('Error: ' + result.message);
            }
        } catch (e) {
            alert('Error restoring: ' + e.message);
        }
    }

    function handleAuthAttempt(event) {
        event.preventDefault();
        const passwordInput = document.getElementById('auth-password-input').value;
        const actionType = document.getElementById('auth-action-type').value;
        const errorMsg = document.getElementById('auth-error-message');

        if (passwordInput === currentPassword) {
            handleAuthSuccess(actionType);
        } else {
            errorMsg.style.display = 'block';
        }
    }

    // --- EXPORT FUNCTIONALITY ---
    function exportDashboardToExcel() {
        if (!todayData || Object.keys(todayData).length === 0) {
            alert("No data available to export.");
            return;
        }

        const wb = XLSX.utils.book_new();
        const wsData = [];

        // Title
        wsData.push(["PRODUCTION DASHBOARD EXPORT", `Date: ${currentDateKey}`]);
        wsData.push([]); // Empty row

        // 1. Daily Values
        wsData.push(["DAILY VALUES"]);
        wsData.push(["LV Production Value", "Productivity (%)", "Schedule Avg (%)"]);
        const dv = todayData.daily_values || {};
        wsData.push([dv.lv_production_value || 0, dv.productivity_value || 0, dv.schedule_average || 0]);
        wsData.push([]);

        // 2. Monthly Totals
        wsData.push(["MONTHLY TOTALS (OUTPUT)"]);
        wsData.push(["Auto Crimp", "Semi Crimp", "Soldering"]);
        const mt = todayData.monthly_totals || {};
        wsData.push([mt.auto_crimp_output || 0, mt.semi_crimp_output || 0, mt.soldering_output || 0]);
        wsData.push([]);

        // 3. Shift Breakdown
        wsData.push(["SHIFT BREAKDOWN (QTY)"]);
        wsData.push(["Machine", "Shift A", "Shift B", "Shift C"]);
        const sb = todayData.shift_breakdown || {};
        wsData.push(["Auto Crimp", (sb.auto_crimp?.shift_a || 0), (sb.auto_crimp?.shift_b || 0), (sb.auto_crimp?.shift_c || 0)]);
        wsData.push(["Semi Crimp", (sb.semi_crimp?.shift_a || 0), (sb.semi_crimp?.shift_b || 0), (sb.semi_crimp?.shift_c || 0)]);
        wsData.push(["Soldering", (sb.soldering?.shift_a || 0), (sb.soldering?.shift_b || 0), (sb.soldering?.shift_c || 0)]);
        wsData.push([]);

        // 4. Cuts Averages
        wsData.push(["CUTS AVERAGES"]);
        wsData.push(["Auto Crimp Avg", "Semi Crimp Avg", "Soldering Avg"]);
        const ca = todayData.cuts_averages || {};
        wsData.push([ca.auto_crimp_average || 0, ca.semi_crimp_average || 0, ca.soldering_average || 0]);
        wsData.push([]);

        // 5. Breakdown Time
        wsData.push(["BREAKDOWN TIME (HOURS)"]);
        wsData.push(["Category", "P2", "P7"]);
        const bt = todayData.breakdown_time || {};
        wsData.push(["MSF Daily", bt.msf_plant_2 || 0, bt.msf_plant_7 || 0]);
        wsData.push(["Assembly Daily", bt.assembly_plant_2 || 0, bt.assembly_plant_7 || 0]);
        wsData.push(["MSF Monthly Total", bt.m_total_msf_p2 || 0, bt.m_total_msf_p7 || 0]);
        wsData.push(["Assembly Monthly Total", bt.m_total_assembly_p2 || 0, bt.m_total_assembly_p7 || 0]);
        wsData.push([]);

        // 6. Customer Trend
        wsData.push(["CUSTOMER PRODUCTION TREND"]);
        wsData.push(["Customer", "Overall Output", "Percentage (%)"]);
        if (productionTrendData && productionTrendData.length > 0) {
            productionTrendData.forEach(item => {
                wsData.push([item.customer_name, item.overall_output, item.percentage_input]);
            });
        } else {
            wsData.push(["No trend data available"]);
        }

        const ws = XLSX.utils.aoa_to_sheet(wsData);
        
        // Adjust column widths slightly
        ws['!cols'] = [{wch: 25}, {wch: 15}, {wch: 15}, {wch: 15}];

        XLSX.utils.book_append_sheet(wb, ws, "Dashboard Data");
        XLSX.writeFile(wb, `Dashboard_Export_${currentDateKey}.xlsx`);
    }

    function exportTrendChartDataToCSV() {
        if (!dailyTrendData || dailyTrendData.length === 0) {
            alert("No trend data available to export.");
            return;
        }

        // Filter logic based on date range
        const startDate = document.getElementById('chart-start-date').value;
        const endDate = document.getElementById('chart-end-date').value;
        
        let dataToExport = dailyTrendData;

        if (startDate || endDate) {
            dataToExport = dailyTrendData.filter(item => {
                if (!item.date) return false;
                const itemDate = new Date(item.date);
                let isValid = true;
                if (startDate) isValid = isValid && (itemDate >= new Date(startDate));
                if (endDate) isValid = isValid && (itemDate <= new Date(endDate));
                return isValid;
            });
        }

        if (dataToExport.length === 0) {
            alert("No data found for the selected date range.");
            return;
        }

        const headers = [
            "Date", "LV Production Value", "MSF P2", "MSF P7", "Assembly P2", "Assembly P7",
            "Auto Crimp Avg", "Semi Crimp Avg", "Soldering Avg", "Productivity Value", "Schedule Average"
        ];
        
        const keys = [
            "date", "lv_production_value", "msf_p2", "msf_p7", "assembly_p2", "assembly_p7",
            "auto_crimp_avg", "semi_crimp_avg", "soldering_avg", "productivity_value", "schedule_average"
        ];

        const csvContent = [
            headers.join(","),
            ...dataToExport.map(row => keys.map(key => {
                let val = row[key];
                if (val === null || val === undefined) val = "";
                return JSON.stringify(val); // Handles quoting
            }).join(","))
        ].join("\n");

        const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.setAttribute("href", url);
        link.setAttribute("download", `trend_chart_data_export_${new Date().toISOString().split('T')[0]}.csv`);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }

    function openComparisonModal() {
        if (!todayData?.daily_values || !yesterdayData?.daily_values) {
            alert("Comparison data is not available. Please ensure data exists for both the selected date and the day before.");
            return;
        }

        const container = document.getElementById('comparison-data-container');
        container.innerHTML = ''; // Clear previous data

        // Update modal headers with dates
        document.getElementById('comparison-today-header').textContent = `TODAY (${currentDateKey})`;
        document.getElementById('comparison-yesterday-header').textContent = `YESTERDAY (${getYesterdayDate(currentDateKey)})`;

        const t_dv = todayData.daily_values || {};
        const y_dv = yesterdayData.daily_values || {};
        const t_sb = todayData.shift_breakdown || {};
        const y_sb = yesterdayData.shift_breakdown || {};
        const t_bt = todayData.breakdown_time || {};
        const y_bt = yesterdayData.breakdown_time || {};

        // Helper to create a row
        const createRow = (label, todayVal, yestVal, isFloat = false, places = 2) => {
            const t_val = todayVal || 0;
            const y_val = yestVal || 0;
            const diff = t_val - y_val;

            let diffClass = 'diff-neutral';
            if (diff > 0) diffClass = 'diff-positive';
            if (diff < 0) diffClass = 'diff-negative';
            
            const diffPrefix = diff > 0 ? '+' : '';

            const row = document.createElement('div');
            row.className = 'comparison-row';
            row.innerHTML = `
                <span>${label}</span>
                <span>${formatValue(t_val, isFloat, places)}</span>
                <span>${formatValue(y_val, isFloat, places)}</span>
                <span class="${diffClass}">${diffPrefix}${formatValue(diff, isFloat, places)}</span>
            `;
            return row;
        };
        
        const createHeader = (title) => {
            const header = document.createElement('div');
            header.className = 'comparison-group-header';
            header.textContent = title;
            return header;
        };

        // --- Populate Data ---
        container.appendChild(createHeader('Key Metrics'));
        container.appendChild(createRow('LV Production Value', t_dv.lv_production_value, y_dv.lv_production_value));
        container.appendChild(createRow('Productivity (%)', t_dv.productivity_value, y_dv.productivity_value, true, 1));
        container.appendChild(createRow('Schedule Avg (%)', t_dv.schedule_average, y_dv.schedule_average, true, 1));

        container.appendChild(createHeader('Shift Breakdown (Qty)'));
        container.appendChild(createRow('Auto Crimp - Shift A', t_sb.auto_crimp?.shift_a, y_sb.auto_crimp?.shift_a));
        container.appendChild(createRow('Auto Crimp - Shift B', t_sb.auto_crimp?.shift_b, y_sb.auto_crimp?.shift_b));
        container.appendChild(createRow('Auto Crimp - Shift C', t_sb.auto_crimp?.shift_c, y_sb.auto_crimp?.shift_c));
        container.appendChild(createRow('Semi Crimp - Shift A', t_sb.semi_crimp?.shift_a, y_sb.semi_crimp?.shift_a));
        container.appendChild(createRow('Semi Crimp - Shift B', t_sb.semi_crimp?.shift_b, y_sb.semi_crimp?.shift_b));
        container.appendChild(createRow('Semi Crimp - Shift C', t_sb.semi_crimp?.shift_c, y_sb.semi_crimp?.shift_c));
        container.appendChild(createRow('Soldering - Shift A', t_sb.soldering?.shift_a, y_sb.soldering?.shift_a));
        container.appendChild(createRow('Soldering - Shift B', t_sb.soldering?.shift_b, y_sb.soldering?.shift_b));
        container.appendChild(createRow('Soldering - Shift C', t_sb.soldering?.shift_c, y_sb.soldering?.shift_c));
        
        container.appendChild(createHeader('Daily Breakdown (Hours)'));
        container.appendChild(createRow('MSF P2', t_bt.msf_plant_2, y_bt.msf_plant_2, true));
        container.appendChild(createRow('MSF P7', t_bt.msf_plant_7, y_bt.msf_plant_7, true));
        container.appendChild(createRow('Assembly P2', t_bt.assembly_plant_2, y_bt.assembly_plant_2, true));
        container.appendChild(createRow('Assembly P7', t_bt.assembly_plant_7, y_bt.assembly_plant_7, true));

        openModal('comparison-modal');
    }

    // --- INITIALIZATION & EVENT HANDLERS ---
    function initializeEventHandlers() {
        try {
            // --- MOUSE MOVE EFFECT ---
            document.addEventListener('mousemove', (e) => {
                document.documentElement.style.setProperty('--mouse-x', `${e.clientX}px`);
                document.documentElement.style.setProperty('--mouse-y', `${e.clientY}px`);
            });
        } catch (e) { console.warn("Mouse effect failed", e); }

        // Track form changes globally for modals
        document.addEventListener('input', (e) => {
            const modal = e.target.closest('.modal');
            if (modal) modal.dataset.isDirty = 'true';
        });
        document.addEventListener('change', (e) => {
            const modal = e.target.closest('.modal');
            if (modal) modal.dataset.isDirty = 'true';
        });

        // Date Selector
        document.getElementById('date-selector').addEventListener('change', (e) => {
            fetchDashboardData(e.target.value);
        });

        // --- MENU TOGGLE ---
        const menuBtn = document.getElementById('main-menu-btn');
        const menuDropdown = document.getElementById('main-menu-dropdown');
        
        if (menuBtn && menuDropdown) {
            menuBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                menuDropdown.classList.toggle('show');
                menuBtn.classList.toggle('active');
            });

            document.addEventListener('click', (e) => {
                if (!menuDropdown.contains(e.target) && e.target !== menuBtn) {
                    menuDropdown.classList.remove('show');
                    menuBtn.classList.remove('active');
                }
            });

            // Close menu when an item is clicked
            menuDropdown.querySelectorAll('.menu-item-btn').forEach(btn => {
                btn.addEventListener('click', () => {
                    menuDropdown.classList.remove('show');
                    menuBtn.classList.remove('active');
                });
            });
        }

        // --- DARK MODE TOGGLE ---
        const darkModeToggle = document.getElementById('dark-mode-toggle');
        if (darkModeToggle) {
            darkModeToggle.addEventListener('change', (e) => {
                const theme = e.target.checked ? 'dark' : 'light';
                document.body.setAttribute('data-theme', theme);
                safeStorageSet('dashboardTheme', theme);
                
                // Update Chart defaults for text color
                if (typeof Chart !== 'undefined') {
                    Chart.defaults.color = getComputedStyle(document.documentElement).getPropertyValue('--text-color').trim();
                }

                // Re-initialize gauges to pick up new colors
                initializeGauges(todayData.daily_values?.productivity_value || 0, todayData.daily_values?.schedule_average || 0);
                
                if (document.getElementById('chart-modal').style.display === 'flex' && currentChartKey) {
                    filterAndRenderChart();
                }
            });
        }

        // --- MENU INTERACTIVE EFFECT ---
        document.querySelectorAll('.menu-item-btn, .menu-toggle-btn').forEach(btn => {
            btn.addEventListener('mousemove', (e) => {
                const rect = btn.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;
                btn.style.setProperty('--x', `${x}px`);
                btn.style.setProperty('--y', `${y}px`);
            });
        });

        // --- PASSWORD PROTECTED BUTTONS ---
        document.querySelectorAll('.password-protected-btn').forEach(button => {
            button.addEventListener('click', (e) => {
                const action = button.getAttribute('data-action');
                document.getElementById('auth-action-type').value = action;
                document.getElementById('auth-password-input').value = '';
                document.getElementById('auth-error-message').style.display = 'none';
                openModal('password-prompt-modal');
            });
        });

        // Auth Form Submission (Handles password checking)
        document.getElementById('auth-form').addEventListener('submit', handleAuthAttempt);

        // Change Password button in menu
        document.getElementById('change-password-btn').addEventListener('click', () => {
            // This action is password protected, so we open the auth prompt first.
            document.getElementById('auth-action-type').value = 'password-change';
            document.getElementById('auth-password-input').value = '';
            document.getElementById('auth-error-message').style.display = 'none';
            openModal('password-prompt-modal');
        });

        // Close Modals (generic close buttons)
        document.querySelectorAll('.close-modal-btn, .cancel-modal-btn').forEach(button => {
            button.addEventListener('click', (e) => {
                const modalId = button.getAttribute('data-modal');
                if (modalId) {
                    const modal = document.getElementById(modalId);
                    // Check for unsaved changes (skip for auth modal)
                    if (modalId !== 'password-prompt-modal' && modal.dataset.isDirty === 'true') {
                        if (!confirm("You have unsaved changes. Are you sure you want to discard them?")) {
                            return;
                        }
                        // Clear draft if changes are explicitly discarded
                        if (modalId === 'daily-update-modal') clearDraft(DRAFT_DAILY_KEY);
                        if (modalId === 'trend-update-modal') clearDraft(DRAFT_TREND_KEY);
                    }
                    closeModal(modalId);
                }
            });
        });

        // Auto-calculate Monthly Production Value
        document.getElementById('lv_production_value').addEventListener('input', (e) => {
            const dailyVal = parseFloat(e.target.value) || 0;
            let baseVal = 0;
            
            // Accumulate from previous day's monthly total, unless it's the 1st of the month
            const selectedDate = new Date(currentDateKey);
            if (selectedDate.getDate() !== 1) {
                const y_mt = yesterdayData.monthly_totals || {};
                baseVal = parseFloat(y_mt.production_value_month) || 0;
            }

            const newVal = baseVal + dailyVal;
            const targetInput = document.getElementById('production_value_month');
            if (targetInput) {
                targetInput.value = newVal.toFixed(2);
            }
            document.getElementById('daily-update-modal').dataset.isDirty = 'true';
        });

        // Auto-calculate Breakdown Monthly Totals
        [
            { daily: 'msf_plant_2', total: 'm_total_msf_p2' },
            { daily: 'msf_plant_7', total: 'm_total_msf_p7' },
            { daily: 'assembly_plant_2', total: 'm_total_assembly_p2' },
            { daily: 'assembly_plant_7', total: 'm_total_assembly_p7' }
        ].forEach(map => {
            document.getElementById(map.daily)?.addEventListener('input', (e) => {
                const dailyVal = parseFloat(e.target.value) || 0;
                let baseVal = 0;
                
                // Accumulate from previous day's monthly total, unless it's the 1st of the month
                const selectedDate = new Date(currentDateKey);
                if (selectedDate.getDate() !== 1) {
                    const y_bt = yesterdayData.breakdown_time || {};
                    baseVal = parseFloat(y_bt[map.total]) || 0;
                }

                const newVal = baseVal + dailyVal;
                const targetInput = document.getElementById(map.total);
                if (targetInput) targetInput.value = newVal.toFixed(2);
                document.getElementById('daily-update-modal').dataset.isDirty = 'true';
            });
        });

        // Auto-calculate Machine Output Totals from Shifts in Daily Update Modal
        const outputGroups = [
            { shifts: ['auto_crimp_shift_a', 'auto_crimp_shift_b', 'auto_crimp_shift_c'], total: 'auto_crimp_output' },
            { shifts: ['semi_crimp_shift_a', 'semi_crimp_shift_b', 'semi_crimp_shift_c'], total: 'semi_crimp_output' },
            { shifts: ['soldering_shift_a', 'soldering_shift_b', 'soldering_shift_c'], total: 'soldering_output' }
        ];

        outputGroups.forEach(group => {
            group.shifts.forEach(shiftId => {
                document.getElementById(shiftId)?.addEventListener('input', () => {
                    const dailySum = group.shifts.reduce((sum, id) => sum + (parseFloat(document.getElementById(id).value) || 0), 0);
                    
                    let baseVal = 0;
                    const selectedDate = new Date(currentDateKey);
                    if (selectedDate.getDate() !== 1) {
                        const y_mt = yesterdayData.monthly_totals || {};
                        baseVal = parseFloat(y_mt[group.total]) || 0;
                    }

                    const totalEl = document.getElementById(group.total);
                    if (totalEl) totalEl.value = Math.round(baseVal + dailySum);
                    document.getElementById('daily-update-modal').dataset.isDirty = 'true';
                });
            });
        });

        // Auto-calculate MSF/ASSY Efficiency in modal
        ['input_man_hours_msf', 'output_man_hours_msf', 'input_man_hours_assy', 'output_man_hours_assy'].forEach(id => {
            document.getElementById(id)?.addEventListener('input', updateModalEfficiency);
        });

        // Template Downloaders
        document.getElementById('download-daily-template-btn').addEventListener('click', downloadDailyTemplate);
        document.getElementById('download-trend-template-btn').addEventListener('click', downloadTrendTemplate);

        document.getElementById('upload-daily-btn').addEventListener('click', () => {
             document.getElementById('dailyFileInput').click();
        });
        document.getElementById('upload-trend-btn').addEventListener('click', () => {
             document.getElementById('trendFileInput').click();
        });
        document.getElementById('upload-chart-trend-btn').addEventListener('click', () => { // NEW
             document.getElementById('chartTrendFileInput').click();
        });
        
        document.getElementById('upload-customer-detail-btn')?.addEventListener('click', () => {
            document.getElementById('customerDetailFileInput').click();
        });
        document.getElementById('customerDetailFileInput')?.addEventListener('change', handleCustomerDetailFileSelect);

        document.getElementById('dailyFileInput').addEventListener('change', (e) => handleFileSelect(e, 'daily'));
        document.getElementById('trendFileInput').addEventListener('change', (e) => handleFileSelect(e, 'trend'));
        document.getElementById('chartTrendFileInput').addEventListener('change', (e) => handleChartTrendFileSelect(e)); // NEW
        
        document.getElementById('upload-breakdown-detail-btn')?.addEventListener('click', () => {
            document.getElementById('breakdownDetailFileInput').click();
        });
        document.getElementById('breakdownDetailFileInput')?.addEventListener('change', handleBreakdownDetailFileSelect);

        const partwiseOutputBtn = document.getElementById('partwise-output-btn');
        if (partwiseOutputBtn) {
            partwiseOutputBtn.addEventListener('click', showPartwiseOutput);
        } else {
            console.error("Partwise Output button (ID: partwise-output-btn) not found!");
        }

        // Partwise Output Modal Buttons
        document.getElementById('upload-partwise-btn')?.addEventListener('click', () => {
            document.getElementById('partwiseFileInput').click();
        });
        document.getElementById('partwiseFileInput')?.addEventListener('change', handlePartwiseFileSelect);
        document.getElementById('export-partwise-btn')?.addEventListener('click', exportPartwiseToExcel);
        
        // Partwise Search UI Toggle Logic
        const partwiseSearchInput = document.getElementById('partwise-search-input');
        const partwiseSearchTrigger = document.getElementById('partwise-search-trigger');

        partwiseSearchTrigger?.addEventListener('click', () => {
            const isHidden = partwiseSearchInput.style.opacity === '0';
            if (isHidden) {
                partwiseSearchInput.style.width = '200px';
                partwiseSearchInput.style.padding = '8px 12px';
                partwiseSearchInput.style.border = '1px solid var(--panel-border-color)';
                partwiseSearchInput.style.opacity = '1';
                partwiseSearchInput.style.pointerEvents = 'auto';
                partwiseSearchInput.focus();
            } else {
                partwiseSearchInput.style.width = '0';
                partwiseSearchInput.style.padding = '0';
                partwiseSearchInput.style.border = 'none';
                partwiseSearchInput.style.opacity = '0';
                partwiseSearchInput.style.pointerEvents = 'none';
            }
        });

        partwiseSearchInput?.addEventListener('blur', () => {
            if (partwiseSearchInput.value.trim() === '') {
                partwiseSearchInput.style.width = '0';
                partwiseSearchInput.style.padding = '0';
                partwiseSearchInput.style.border = 'none';
                partwiseSearchInput.style.opacity = '0';
                partwiseSearchInput.style.pointerEvents = 'none';
            }
        });

        // Partwise Search Filter
        partwiseSearchInput?.addEventListener('input', (e) => {
            const searchTerm = e.target.value.toLowerCase();
            const rows = document.querySelectorAll('#partwise-table-body tr');
            
            rows.forEach(row => {
                const customerCell = row.cells[0]?.textContent.toLowerCase() || '';
                const partNoCell = row.cells[1]?.textContent.toLowerCase() || '';
                
                if (customerCell.includes(searchTerm) || partNoCell.includes(searchTerm)) {
                    row.style.display = '';
                } else {
                    row.style.display = 'none';
                }
            });
        });
        
        // Form Submit Listeners
        document.getElementById('daily-update-form').addEventListener('submit', saveDailyUpdate);
        document.getElementById('trend-update-form').addEventListener('submit', saveTrendUpdate);
        document.getElementById('chart-trend-update-form').addEventListener('submit', saveChartTrendUpdate);
        document.getElementById('change-password-form').addEventListener('submit', handlePasswordChange);

        // Draft Auto-Save Listeners
        document.getElementById('daily-update-form').addEventListener('input', saveDailyDraft);
        document.getElementById('trend-update-form').addEventListener('input', saveTrendDraft);
        
        // Add Trend Item Button
        document.getElementById('add-trend-item-btn').addEventListener('click', () => {
            addTrendItem();
            saveTrendDraft();
        });
        
        // Add Chart Trend Item Button
        document.getElementById('add-chart-trend-item-btn').addEventListener('click', () => addChartTrendItem());

        // Reset Form Buttons
        document.getElementById('reset-daily-btn').addEventListener('click', () => {
            if (confirm("Are you sure you want to discard the draft and reset to the original data?")) {
                clearDraft(DRAFT_DAILY_KEY);
                populateDailyForm(todayData);
                updateModalEfficiency();
                document.getElementById('daily-update-modal').dataset.isDirty = 'false';
            }
        });

        document.getElementById('reset-trend-btn').addEventListener('click', () => {
            if (confirm("Are you sure you want to discard the draft and reset to the original data?")) {
                clearDraft(DRAFT_TREND_KEY);
                const listContainer = document.getElementById('trend-data-list');
                listContainer.innerHTML = '<div class="section-title"><i class="fa-solid fa-list"></i> Customer Breakdown List</div>';
                if (productionTrendData.length === 0) {
                    addTrendItem();
                } else {
                    productionTrendData.forEach(item => addTrendItem(item));
                }
                document.getElementById('trend-update-modal').dataset.isDirty = 'false';
            }
        });

        document.getElementById('reset-chart-trend-btn').addEventListener('click', () => {
            if (confirm("Are you sure you want to reset the form to the original data?")) {
                const listContainer = document.getElementById('chart-trend-data-list');
                listContainer.innerHTML = '<div class="section-title"><i class="fa-solid fa-list"></i> Historical Data Points</div>';
                if (dailyTrendData.length === 0) {
                    addChartTrendItem();
                } else {
                    dailyTrendData.forEach(item => addChartTrendItem(item));
                }
                document.getElementById('chart-trend-update-modal').dataset.isDirty = 'false';
            }
        });
        
        // Trend Search Filter
        document.getElementById('trend-search-input').addEventListener('input', (e) => {
            const searchTerm = e.target.value.toLowerCase();
            document.querySelectorAll('.trend-item-entry').forEach(item => {
                const nameInput = item.querySelector('input[name="customer_name"]');
                const name = nameInput ? nameInput.value.toLowerCase() : '';
                if (name.includes(searchTerm)) {
                    item.style.display = ''; // Revert to default (grid)
                } else {
                    item.style.display = 'none';
                }
            });
        });

        // Trend Item Remove Delegation
        document.getElementById('trend-data-list').addEventListener('click', (e) => {
            if (e.target.classList.contains('remove-trend-btn')) {
                const index = e.target.closest('.trend-item-entry').getAttribute('data-index');
                openConfirmation("Are you sure you want to delete this customer trend item?", () => {
                    window.removeTrendItem(index);
                    saveTrendDraft();
                });
            }
        });

        // Chart Trend Item Remove/Duplicate Delegation
        document.getElementById('chart-trend-data-list').addEventListener('click', (e) => {
            if (e.target.classList.contains('chart-trend-remove-btn')) {
                const index = e.target.closest('.chart-trend-item-entry').getAttribute('data-index');
                openConfirmation("Are you sure you want to delete this data point?", () => {
                    window.removeChartTrendItem(index);
                });
            } else if (e.target.classList.contains('chart-trend-duplicate-btn')) {
                const entry = e.target.closest('.chart-trend-item-entry');
                const inputs = entry.querySelectorAll('input');
                const data = {};
                inputs.forEach(input => {
                    data[input.name] = input.type === 'number' ? (parseFloat(input.value) || 0) : input.value;
                });
                addChartTrendItem(data);
            }
        });

        // NEW: Customer Trend Upload Button
        document.getElementById('upload-customer-trend-btn').addEventListener('click', () => {
            document.getElementById('customerTrendFileInput').click();
        });
        document.getElementById('customerTrendFileInput').addEventListener('change', handleCustomerTrendFileSelect);

        // Close Chart Modal
        document.getElementById('close-chart-btn').addEventListener('click', () => closeModal('chart-modal'));
        
        // Chart Date Filter Listeners
        document.getElementById('chart-start-date').addEventListener('change', filterAndRenderChart);
        document.getElementById('chart-end-date').addEventListener('change', filterAndRenderChart);
        
        // Toggle Chart Type Button
        document.getElementById('toggle-chart-type-btn').addEventListener('click', () => {
            currentChartType = currentChartType === 'line' ? 'bar' : 'line';
            filterAndRenderChart();
        });
        
        // Reset Chart Filter Button
        document.getElementById('reset-chart-filter-btn').addEventListener('click', () => {
            document.getElementById('chart-start-date').value = '';
            document.getElementById('chart-end-date').value = '';
            filterAndRenderChart();
        });
        
        // Export Chart CSV Button
        document.getElementById('export-chart-csv-btn').addEventListener('click', exportTrendChartDataToCSV);

        // Export Excel Button
        document.getElementById('export-excel-btn').addEventListener('click', exportDashboardToExcel);

        // Comparison Modal Button
        document.getElementById('compare-data-btn').addEventListener('click', openComparisonModal);

        // --- CHART SHORTCUT LISTENERS --- 
        document.querySelectorAll('.shortcut-item').forEach(item => {
            item.addEventListener('click', () => {
                const chartKey = item.getAttribute('data-chart');
                if (chartKey) {
                    handleChartClick(chartKey);
                }
            });
        });

        // --- Reports Modal Logic ---
        const reportsBtn = document.getElementById('reports-btn');
        if (reportsBtn) {
            reportsBtn.addEventListener('click', () => {
                openModal('reports-modal');
                loadActivityHistory();
            });
        }

        const applyHistoryBtn = document.getElementById('applyHistoryFilterBtn');
        if(applyHistoryBtn) {
            applyHistoryBtn.addEventListener('click', loadActivityHistory);
        }

        const resetHistoryBtn = document.getElementById('resetHistoryFilterBtn');
        if(resetHistoryBtn) {
            resetHistoryBtn.addEventListener('click', () => {
                document.getElementById('historyFilterStart').value = '';
                document.getElementById('historyFilterEnd').value = '';
                loadActivityHistory();
            });
        }

        async function loadActivityHistory() {
            const tbody = document.getElementById('activityHistoryTableBody');
            if (!tbody) return;
            tbody.innerHTML = '<tr><td colspan="3" style="text-align: center;">Loading...</td></tr>';

            try {
                const response = await makeApiCall('/history/activity'); // Using the API wrapper
                const history = Array.isArray(response) ? response : [];

                const startFilter = document.getElementById('historyFilterStart').value;
                const endFilter = document.getElementById('historyFilterEnd').value;

                let filteredHistory = history;
                if (startFilter || endFilter) {
                    const startDate = startFilter ? new Date(startFilter) : null;
                    if (startDate) startDate.setHours(0, 0, 0, 0);
                    const endDate = endFilter ? new Date(endFilter) : null;
                    if (endDate) endDate.setHours(23, 59, 59, 999);

                    filteredHistory = history.filter(item => {
                        const itemDate = new Date(item.timestamp);
                        if (startDate && itemDate < startDate) return false;
                        if (endDate && itemDate > endDate) return false;
                        return true;
                    });
                }

                tbody.innerHTML = '';
                if (filteredHistory.length === 0) {
                    tbody.innerHTML = '<tr><td colspan="3" style="text-align: center;">No activity found for the selected period.</td></tr>';
                    return;
                }

                filteredHistory.forEach(item => {
                    const tr = document.createElement('tr');
                    const details = JSON.stringify(item.details, null, 2);
                    tr.innerHTML = `
                        <td>${new Date(item.timestamp).toLocaleString()}</td>
                        <td><span class="activity-badge">${item.type}</span></td>
                        <td><pre>${details}</pre></td>
                    `;
                    tbody.appendChild(tr);
                });
            } catch (error) {
                tbody.innerHTML = `<tr><td colspan="3" style="text-align: center; color: var(--error-color);">Error loading history: ${error.message}</td></tr>`;
            }
        }

        // Initial dashboard state
        const today = formatDate(new Date());
        document.getElementById('date-selector').value = today;
        fetchDashboardData(today); 
    }

    // --- INITIALIZATION ---
    function initialize() {
        // Initialize Theme First
        const savedTheme = safeStorageGet('dashboardTheme') || 'light';
        document.body.setAttribute('data-theme', savedTheme);
        if (savedTheme === 'dark' && document.getElementById('dark-mode-toggle')) {
            document.getElementById('dark-mode-toggle').checked = true;
        }

        try {
            if (typeof Chart !== 'undefined') {
                Chart.register(ChartDataLabels);
                if (typeof ChartZoom !== 'undefined') { // Check for ChartZoom directly
                    Chart.register(ChartZoom);
                }
                Chart.defaults.font.family = 'sans-serif';
                Chart.defaults.color = getComputedStyle(document.documentElement).getPropertyValue('--text-color').trim();
            } else {
                console.error("Chart.js library not loaded.");
            }
        } catch (error) {
            console.error("Error initializing Chart.js:", error);
        }
        
        initializeEventHandlers(); 
    }

    // --- NEW: Breakdown detail popup logic ---
    window.openBreakdownPopup = function() {
        filterBreakdownTable(); // Initial render
        openModal('breakdown-detail-modal');
    };

    window.filterBreakdownTable = function() {
        const filter = document.getElementById('breakdown-dept-filter').value;
        const tbody = document.getElementById('breakdown-detail-body');
        const dv = todayData.daily_values || {};
        const bt = todayData.breakdown_time || {};
        
        tbody.innerHTML = '';

        const rows = [
            { dept: 'MSF', down: (bt.msf_plant_2 || 0) + (bt.msf_plant_7 || 0), input: dv.input_man_hours_msf || 0, output: dv.output_man_hours_msf || 0 },
            { dept: 'ASSY', down: (bt.assembly_plant_2 || 0) + (bt.assembly_plant_7 || 0), input: dv.input_man_hours_assy || 0, output: dv.output_man_hours_assy || 0 }
        ];

        rows.forEach(r => {
            if (filter !== 'ALL' && r.dept !== filter) return;

            const eff = r.input > 0 ? (r.output / r.input) * 100 : 0;
            const effColor = eff >= 100 ? 'var(--success-color)' : (eff < 85 ? 'var(--error-color)' : 'var(--warning-color)');

            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td class="fw-bold">${r.dept}</td>
                <td class="text-danger fw-bold">${r.down.toFixed(2)}</td>
                <td>${r.input.toFixed(2)}</td>
                <td>${r.output.toFixed(2)}</td>
                <td class="fw-bold" style="color: ${effColor}; cursor: help;" title="Efficiency = (Output / Input) * 100">${eff.toFixed(1)}%</td>
            `;
            tbody.appendChild(tr);
        });

        if (tbody.innerHTML === '') {
            tbody.innerHTML = '<tr><td colspan="4" class="text-center text-muted">No data for selected department</td></tr>';
        }
    };

    // --- NEW: Breakdown Detail File Upload Logic ---
    async function handleBreakdownDetailFileSelect(event) {
        const file = event.target.files[0];
        const statusEl = document.getElementById('breakdown-detail-upload-status');
        if (!file) return;
        
        statusEl.textContent = 'Processing...';
        try {
            const data = await readExcelFile(file);
            await processBreakdownDetailFileData(data);
        } catch (error) {
            statusEl.textContent = `❌ ${error.message}`;
        } finally {
            event.target.value = '';
        }
    }

    async function processBreakdownDetailFileData(dataRows) {
        if (dataRows.length === 0) throw new Error("Excel is empty.");
        const row = dataRows[0];
        
        const getVal = (keys) => {
            if (!Array.isArray(keys)) keys = [keys];
            const rowKeys = Object.keys(row);
            for (const searchKey of keys) {
                const normalize = k => k.toLowerCase().trim().replace(/_/g, ' ').replace(/\s+/g, ' ');
                const target = normalize(searchKey);
                const foundKey = rowKeys.find(k => normalize(k) === target);
                if (foundKey !== undefined) return parseFloat(row[foundKey]) || 0;
            }
            return null;
        };

        // Merge with existing data to avoid data loss
        const payload = JSON.parse(JSON.stringify(todayData || { daily_values: {}, breakdown_time: {} }));
        if (!payload.daily_values) payload.daily_values = {};
        if (!payload.breakdown_time) payload.breakdown_time = {};

        const updates = {
            input_man_hours_msf: getVal(['Input MH MSF', 'Input Man Hours MSF']),
            input_man_hours_assy: getVal(['Input MH ASSY', 'Input Man Hours ASSY']),
            output_man_hours_msf: getVal(['Output MH MSF', 'Output Man Hours MSF']),
            output_man_hours_assy: getVal(['Output MH ASSY', 'Output Man Hours ASSY']),
            msf_plant_2: getVal(['MSF Down Hours', 'Breakdown MSF', 'MSF P2 Daily']),
            msf_plant_7: getVal(['MSF P7 Daily']),
            assembly_plant_2: getVal(['ASSY Down Hours', 'Breakdown ASSY', 'Assembly P2 Daily']),
            assembly_plant_7: getVal(['Assembly P7 Daily'])
        };

        // Apply only non-null values
        Object.keys(updates).forEach(key => {
            if (updates[key] !== null) {
                if (key.includes('man_hours')) payload.daily_values[key] = updates[key];
                else payload.breakdown_time[key] = updates[key];
            }
        });

        const result = await makeApiCall(`/data/${currentDateKey}`, 'PUT', { date: currentDateKey, daily: payload });
        if (result && result.status === 'success') {
            await fetchDashboardData(currentDateKey);
            document.getElementById('breakdown-detail-upload-status').textContent = '✅ Updated';
            
            // Refresh the popup table if it's still open
            if (document.getElementById('breakdown-detail-modal').style.display === 'flex') {
                filterBreakdownTable();
            }
            
            setTimeout(() => { document.getElementById('breakdown-detail-upload-status').textContent = ''; }, 3000);
        } else {
            throw new Error(result.message || 'API Error');
        }
    }

    initialize();
});