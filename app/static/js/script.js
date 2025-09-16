const API_BASE = '';
let activeTab = 'scraping';

// Tab switching
function switchTab(tabName) {
    // Update active tab
    document.querySelectorAll('.tab').forEach(tab => tab.classList.remove('active'));
    document.querySelector(`[onclick="switchTab('${tabName}')"]`).classList.add('active');

    // Show/hide content
    document.querySelectorAll('.content').forEach(content => content.classList.add('hidden'));
    document.getElementById(`${tabName}-tab`).classList.remove('hidden');

    activeTab = tabName;

    // Load data for specific tabs
    if (tabName === 'tasks') refreshTasks();
    if (tabName === 'files') refreshFiles();
}

// API helper function
async function apiCall(endpoint, method = 'GET', data = null) {
    try {
        const options = {
            method,
            headers: {
                'Content-Type': 'application/json',
            },
        };

        if (data) {
            options.body = JSON.stringify(data);
        }

        const response = await fetch(`${API_BASE}${endpoint}`, options);
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        return await response.json();
    } catch (error) {
        console.error('API call failed:', error);
        showAlert('API call failed: ' + error.message, 'error');
        throw error;
    }
}

// Show alert messages
function showAlert(message, type = 'info') {
    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type}`;
    alertDiv.textContent = message;
    
    const container = document.querySelector('.container');
    container.insertBefore(alertDiv, container.firstChild.nextSibling);
    
    setTimeout(() => alertDiv.remove(), 5000);
}

// Start scraping
async function startScraping() {
    const config = {
        base_url: document.getElementById('base_url').value,
        max_pages: parseInt(document.getElementById('max_pages').value),
        delay_min: parseFloat(document.getElementById('delay_min').value),
        delay_max: parseFloat(document.getElementById('delay_max').value),
        use_selenium: document.getElementById('use_selenium').checked,
        save_html: document.getElementById('save_html').checked,
        respect_robots: document.getElementById('respect_robots').checked,
        max_workers: parseInt(document.getElementById('max_workers').value),
        include_patterns: document.getElementById('include_patterns').value.split('\n').filter(p => p.trim()),
        exclude_patterns: document.getElementById('exclude_patterns').value.split('\n').filter(p => p.trim())
    };

    if (!config.base_url) {
        showAlert('Please enter a website URL', 'error');
        return;
    }

    try {
        const result = await apiCall('/scrape', 'POST', config);
        showAlert(`Scraping started! Task ID: ${result.task_id}`, 'success');
        
        // Switch to tasks tab and refresh
        switchTab('tasks');
    } catch (error) {
        showAlert('Failed to start scraping', 'error');
    }
}

// Generate quick config
async function generateQuickConfig() {
    const url = document.getElementById('base_url').value;
    const websiteType = document.getElementById('website_type').value;
    const maxPages = parseInt(document.getElementById('max_pages').value);

    if (!url) {
        showAlert('Please enter a website URL', 'error');
        return;
    }

    try {
        const result = await apiCall('/quick-config', 'POST', {
            url: url,
            website_type: websiteType,
            max_pages: maxPages,
            use_login: false
        });

        // Apply the generated config to the form
        const config = result.config;
        document.getElementById('delay_min').value = config.delay_min;
        document.getElementById('delay_max').value = config.delay_max;
        document.getElementById('use_selenium').checked = config.use_selenium;
        document.getElementById('include_patterns').value = config.include_patterns?.join('\n') || '';
        document.getElementById('exclude_patterns').value = config.exclude_patterns?.join('\n') || '';

        showAlert('Quick configuration applied!', 'success');
    } catch (error) {
        showAlert('Failed to generate quick config', 'error');
    }
}

// Analyze website
async function analyzeWebsite() {
    const url = document.getElementById('analysis_url').value;
    
    if (!url) {
        showAlert('Please enter a website URL', 'error');
        return;
    }

    const resultsDiv = document.getElementById('analysis-results');
    resultsDiv.innerHTML = '<div class="loading"></div> Analyzing website...';

    try {
        const result = await apiCall('/analyze', 'POST', { url: url });
        
        if (result.status === 'success') {
            const analysis = result.analysis;
            const suggestedConfig = result.suggested_config;

            resultsDiv.innerHTML = `
                <div class="alert alert-success">Analysis completed successfully!</div>
                
                <h3>Website Information</h3>
                <p><strong>Title:</strong> ${analysis.basic_info.title}</p>
                <p><strong>Technology:</strong> ${analysis.basic_info.technology.join(', ') || 'Unknown'}</p>
                <p><strong>Page Size:</strong> ${(analysis.basic_info.page_size / 1024).toFixed(1)} KB</p>
                
                <h3>Suggested Configuration</h3>
                <p><strong>Website Type:</strong> ${suggestedConfig.website_type}</p>
                <p><strong>Use Selenium:</strong> ${suggestedConfig.use_selenium ? 'Yes' : 'No'}</p>
                <p><strong>Suggested Max Pages:</strong> ${suggestedConfig.max_pages}</p>
                <p><strong>Recommended Delays:</strong> ${suggestedConfig.delay_min}s - ${suggestedConfig.delay_max}s</p>
                
                <button class="btn" onclick="applyAnalysisConfig(${JSON.stringify(suggestedConfig).replace(/"/g, '&quot;')})">
                    Apply Configuration
                </button>
            `;
        }
    } catch (error) {
        resultsDiv.innerHTML = '<div class="alert alert-error">Analysis failed</div>';
    }
}

// Apply analysis configuration
function applyAnalysisConfig(config) {
    document.getElementById('base_url').value = config.base_url || document.getElementById('analysis_url').value;
    document.getElementById('max_pages').value = config.max_pages;
    document.getElementById('delay_min').value = config.delay_min;
    document.getElementById('delay_max').value = config.delay_max;
    document.getElementById('use_selenium').checked = config.use_selenium;
    
    // Switch to scraping tab
    switchTab('scraping');
    showAlert('Configuration applied! You can now start scraping.', 'success');
}

// Refresh tasks
async function refreshTasks() {
    const tasksDiv = document.getElementById('tasks-list');
    tasksDiv.innerHTML = '<div class="loading"></div> Loading tasks...';

    try {
        const tasks = await apiCall('/tasks');
        
        if (tasks.length === 0) {
            tasksDiv.innerHTML = '<p>No tasks found. Start a scraping job to see tasks here.</p>';
            return;
        }

        tasksDiv.innerHTML = tasks.map(task => `
            <div class="task-item">
                <div class="task-header">
                    <div>
                        <strong>Task ${task.task_id.substring(0, 8)}</strong>
                        <span class="status-indicator status-${task.status}">${task.status}</span>
                    </div>
                    <div>
                        <button class="btn btn-secondary" onclick="viewTask('${task.task_id}')">View</button>
                        ${task.status === 'running' ? `<button class="btn btn-danger" onclick="cancelTask('${task.task_id}')">Cancel</button>` : ''}
                    </div>
                </div>
                <p><strong>Created:</strong> ${new Date(task.created_at).toLocaleString()}</p>
                ${task.result ? `
                    <p><strong>Result:</strong> ${task.result.pages_scraped || 0} pages scraped</p>
                ` : ''}
                ${task.error ? `
                    <p><strong>Error:</strong> <span style="color: #dc3545;">${task.error}</span></p>
                ` : ''}
            </div>
        `).join('');
    } catch (error) {
        tasksDiv.innerHTML = '<div class="alert alert-error">Failed to load tasks</div>';
    }
}

// View task details
async function viewTask(taskId) {
    try {
        const task = await apiCall(`/tasks/${taskId}`);
        
        const details = `
            Task ID: ${task.task_id}
            Status: ${task.status}
            Created: ${new Date(task.created_at).toLocaleString()}
            Updated: ${new Date(task.updated_at).toLocaleString()}
            
            ${task.result ? `Results:
- Pages scraped: ${task.result.pages_scraped || 0}
- Failed URLs: ${task.result.failed_urls || 0}
- Success rate: ${(task.result.success_rate || 0).toFixed(1)}%
- Output directory: ${task.result.output_directory || 'N/A'}` : ''}
            
            ${task.error ? `Error: ${task.error}` : ''}
        `;
        
        alert(details);
    } catch (error) {
        showAlert('Failed to load task details', 'error');
    }
}

// Cancel task
async function cancelTask(taskId) {
    if (!confirm('Are you sure you want to cancel this task?')) return;

    try {
        await apiCall(`/tasks/${taskId}`, 'DELETE');
        showAlert('Task cancelled', 'success');
        refreshTasks();
    } catch (error) {
        showAlert('Failed to cancel task', 'error');
    }
}

// Search content
async function searchContent() {
    const query = document.getElementById('search_query').value;
    const dbPath = document.getElementById('search_db_path').value;
    const nResults = parseInt(document.getElementById('search_results').value);

    if (!query.trim()) {
        showAlert('Please enter a search query', 'error');
        return;
    }

    const resultsDiv = document.getElementById('search-results');
    resultsDiv.innerHTML = '<div class="loading"></div> Searching...';

    try {
        const result = await apiCall('/search', 'POST', {
            query: query,
            db_path: dbPath,
            n_results: nResults,
            detailed: false
        });

        if (result.status === 'success' && result.results.length > 0) {
            resultsDiv.innerHTML = `
                <h3>Search Results for "${query}"</h3>
                <div class="search-results">
                    ${result.results.map((item, index) => `
                        <div class="search-result">
                            <h4>Result ${index + 1} (Relevance: ${((1 - item.distance) * 100).toFixed(1)}%)</h4>
                            <div class="metadata">
                                ${item.metadata.title ? `<strong>Title:</strong> ${item.metadata.title}<br>` : ''}
                                ${item.metadata.url ? `<strong>URL:</strong> <a href="${item.metadata.url}" target="_blank">${item.metadata.url}</a><br>` : ''}
                                ${item.metadata.content_type ? `<strong>Type:</strong> ${item.metadata.content_type}` : ''}
                            </div>
                            <div class="content">
                                ${item.text.substring(0, 300)}${item.text.length > 300 ? '...' : ''}
                            </div>
                        </div>
                    `).join('')}
                </div>
            `;
        } else {
            resultsDiv.innerHTML = '<div class="alert alert-info">No results found for your query.</div>';
        }
    } catch (error) {
        resultsDiv.innerHTML = '<div class="alert alert-error">Search failed</div>';
    }
}

// Refresh files
async function refreshFiles() {
    const filesDiv = document.getElementById('files-list');
    filesDiv.innerHTML = '<div class="loading"></div> Loading files...';

    try {
        const result = await apiCall('/files/list');
        
        if (result.directories.length === 0) {
            filesDiv.innerHTML = '<p>No scraped content found. Start a scraping job first.</p>';
            return;
        }

        filesDiv.innerHTML = `
            <h3>Scraped Content Directories</h3>
            ${result.directories.map(dir => `
                <div class="task-item">
                    <div class="task-header">
                        <div>
                            <strong>${dir.name}</strong>
                        </div>
                        <div>
                            ${dir.has_report ? `<a href="/files/report/${dir.name}" target="_blank" class="btn btn-secondary">View Report</a>` : ''}
                            <button class="btn btn-success" onclick="downloadFiles('${dir.name}', 'json')">Download JSON</button>
                            <button class="btn btn-success" onclick="downloadFiles('${dir.name}', 'html')">Download HTML</button>
                        </div>
                    </div>
                    <p><strong>JSON files:</strong> ${dir.json_files} | <strong>HTML files:</strong> ${dir.html_files}</p>
                    <p><strong>Path:</strong> ${dir.path}</p>
                    ${dir.has_database ? '<p><span style="color: #28a745;">✓</span> Database available</p>' : ''}
                </div>
            `).join('')}
        `;
    } catch (error) {
        filesDiv.innerHTML = '<div class="alert alert-error">Failed to load files</div>';
    }
}

// Download files
async function downloadFiles(directory, fileType) {
    try {
        const url = `/files/download/${directory}?file_type=${fileType}`;
        const link = document.createElement('a');
        link.href = url;
        link.download = `${directory}_${fileType}.zip`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        
        showAlert(`Download started for ${directory} ${fileType} files`, 'success');
    } catch (error) {
        showAlert('Download failed', 'error');
    }
}

// Initialize the page
document.addEventListener('DOMContentLoaded', function() {
    console.log('Web Scraper Dashboard initialized');
    
    // Load initial tasks
    refreshTasks();
    
    // Auto-refresh tasks every 30 seconds if on tasks tab
    setInterval(() => {
        if (activeTab === 'tasks') {
            refreshTasks();
        }
    }, 30000);
});