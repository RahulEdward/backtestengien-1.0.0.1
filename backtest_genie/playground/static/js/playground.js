// BacktestGenie AGI Playground
class PlaygroundApp {
    constructor() {
        this.socket = io();
        this.currentFeature = null;
        this.charts = {};
        this.isLiveMode = false;
        this.systemMetrics = {};
        this.brokerConnections = {};
        this.init();
    }

    init() {
        this.bindEvents();
        this.setupWebSocket();
        this.initializeNeuralBackground();
        this.startSystemMonitoring();
        this.displayStartupMessage();
        console.log('🚀 BacktestGenie AGI Platform Initialized');
    }

    displayStartupMessage() {
        const messages = [
            '🧠 Initializing AGI Trading Intelligence...',
            '📊 Loading Market Data Streams...',
            '🔗 Establishing Broker Connections...',
            '⚡ Neural Networks Online...',
            '🎯 Risk Management Systems Active...',
            '✅ BacktestGenie AGI Ready!'
        ];

        console.log('%c╔══════════════════════════════════════╗', 'color: #3b82f6; font-weight: bold;');
        console.log('%c║        BacktestGenie AGI v2.0        ║', 'color: #3b82f6; font-weight: bold;');
        console.log('%c║    Professional Trading Platform     ║', 'color: #3b82f6; font-weight: bold;');
        console.log('%c╚══════════════════════════════════════╝', 'color: #3b82f6; font-weight: bold;');
        console.log('');

        messages.forEach((msg, index) => {
            setTimeout(() => {
                console.log(`%c${msg}`, 'color: #22c55e; font-weight: 600;');
                if (index === messages.length - 1) {
                    console.log('');
                    console.log('%c🌟 System Status: OPERATIONAL', 'color: #22c55e; font-size: 14px; font-weight: bold;');
                    console.log('%c📈 Ready for Trading Operations', 'color: #3b82f6; font-size: 12px;');
                }
            }, index * 500);
        });
    }

    initializeNeuralBackground() {
        const neuralBg = document.getElementById('neuralBg');
        if (!neuralBg) return;

        // Create neural network nodes
        for (let i = 0; i < 20; i++) {
            const node = document.createElement('div');
            node.className = 'neural-node';
            node.style.left = Math.random() * 100 + '%';
            node.style.top = Math.random() * 100 + '%';
            node.style.animationDelay = Math.random() * 2 + 's';
            neuralBg.appendChild(node);
        }

        // Create connections
        for (let i = 0; i < 15; i++) {
            const connection = document.createElement('div');
            connection.className = 'neural-connection';
            connection.style.left = Math.random() * 100 + '%';
            connection.style.top = Math.random() * 100 + '%';
            connection.style.width = Math.random() * 200 + 50 + 'px';
            connection.style.transform = `rotate(${Math.random() * 360}deg)`;
            connection.style.animationDelay = Math.random() * 3 + 's';
            neuralBg.appendChild(connection);
        }
    }

    startSystemMonitoring() {
        setInterval(() => {
            this.updateSystemMetrics();
        }, 2000);
    }

    updateSystemMetrics() {
        // Simulate real system metrics
        const cpu = Math.floor(Math.random() * 30) + 20;
        const memory = Math.floor(Math.random() * 40) + 50;
        const network = Math.random() > 0.9 ? 'Offline' : 'Online';

        document.getElementById('cpuUsage').textContent = cpu + '%';
        document.getElementById('memoryUsage').textContent = memory + '%';
        document.getElementById('networkStatus').textContent = network;

        // Update connection status
        const statusIcon = document.getElementById('connectionStatus');
        const statusText = document.getElementById('connectionText');
        
        if (network === 'Online') {
            statusIcon.className = 'fas fa-circle text-success me-1';
            statusText.textContent = this.isLiveMode ? 'Live Trading' : 'Demo Mode';
        } else {
            statusIcon.className = 'fas fa-circle text-danger me-1';
            statusText.textContent = 'Disconnected';
        }
    }

    toggleMode() {
        this.isLiveMode = !this.isLiveMode;
        const toggle = document.getElementById('modeToggle');
        const statusText = document.getElementById('connectionText');
        
        if (this.isLiveMode) {
            toggle.classList.add('live');
            statusText.textContent = 'Live Trading';
            this.showAlert('⚡ Switched to LIVE TRADING mode', 'warning');
            console.log('%c🔴 LIVE TRADING MODE ACTIVATED', 'color: #ef4444; font-weight: bold; font-size: 14px;');
        } else {
            toggle.classList.remove('live');
            statusText.textContent = 'Demo Mode';
            this.showAlert('🎯 Switched to DEMO mode', 'info');
            console.log('%c🟡 DEMO MODE ACTIVATED', 'color: #f59e0b; font-weight: bold; font-size: 14px;');
        }
        
        // Reload current feature with new mode
        if (this.currentFeature) {
            this.loadFeature(this.currentFeature);
        }
    }

    toggleSidebar() {
        const sidebarContainer = document.getElementById('sidebarContainer');
        const mainContent = document.getElementById('mainContent');
        const toggleButton = document.getElementById('sidebarToggle');
        const toggleIcon = toggleButton.querySelector('i');
        
        // Check if mobile view
        const isMobile = window.innerWidth <= 768;
        
        if (isMobile) {
            // Mobile behavior - overlay sidebar
            if (sidebarContainer.classList.contains('show')) {
                sidebarContainer.classList.remove('show');
                toggleIcon.className = 'fas fa-bars';
                console.log('📁 Mobile sidebar hidden');
            } else {
                sidebarContainer.classList.add('show');
                toggleIcon.className = 'fas fa-times';
                console.log('📂 Mobile sidebar shown');
            }
        } else {
            // Desktop behavior - collapse/expand
            if (sidebarContainer.classList.contains('collapsed')) {
                // Show sidebar
                sidebarContainer.classList.remove('collapsed');
                mainContent.classList.remove('expanded');
                toggleIcon.className = 'fas fa-bars';
                this.hideSidebarMini();
                console.log('📂 Sidebar expanded');
            } else {
                // Hide sidebar
                sidebarContainer.classList.add('collapsed');
                mainContent.classList.add('expanded');
                toggleIcon.className = 'fas fa-chevron-right';
                this.showSidebarMini();
                console.log('📁 Sidebar collapsed');
            }
        }
    }

    showSidebarMini() {
        // Create mini sidebar if it doesn't exist
        let miniSidebar = document.getElementById('sidebarMini');
        if (!miniSidebar) {
            miniSidebar = document.createElement('div');
            miniSidebar.id = 'sidebarMini';
            miniSidebar.className = 'sidebar-mini';
            
            // Add mini items for each feature
            const features = document.querySelectorAll('.feature-item');
            features.forEach(feature => {
                const icon = feature.querySelector('i').className;
                const name = feature.querySelector('h6').textContent;
                const featureId = feature.dataset.feature;
                
                const miniItem = document.createElement('div');
                miniItem.className = 'sidebar-mini-item';
                miniItem.dataset.feature = featureId;
                miniItem.innerHTML = `
                    <i class="${icon}"></i>
                    <div class="tooltip-text">${name}</div>
                `;
                
                miniItem.addEventListener('click', () => {
                    this.loadFeature(featureId);
                });
                
                miniSidebar.appendChild(miniItem);
            });
            
            document.body.appendChild(miniSidebar);
        }
        
        miniSidebar.classList.add('show');
    }

    hideSidebarMini() {
        const miniSidebar = document.getElementById('sidebarMini');
        if (miniSidebar) {
            miniSidebar.classList.remove('show');
        }
    }

    bindEvents() {
        // Feature selection
        document.querySelectorAll('.feature-item').forEach(item => {
            item.addEventListener('click', (e) => {
                e.preventDefault();
                const feature = e.currentTarget.dataset.feature;
                this.loadFeature(feature);
            });
        });

        // Keyboard shortcuts
        document.addEventListener('keydown', (e) => {
            // Ctrl/Cmd + B to toggle sidebar
            if ((e.ctrlKey || e.metaKey) && e.key === 'b') {
                e.preventDefault();
                this.toggleSidebar();
            }
            
            // Escape to close sidebar on mobile
            if (e.key === 'Escape' && window.innerWidth <= 768) {
                const sidebarContainer = document.getElementById('sidebarContainer');
                if (sidebarContainer.classList.contains('show')) {
                    this.toggleSidebar();
                }
            }
        });

        // Handle window resize
        window.addEventListener('resize', () => {
            const sidebarContainer = document.getElementById('sidebarContainer');
            const mainContent = document.getElementById('mainContent');
            
            if (window.innerWidth <= 768) {
                // Mobile view - ensure sidebar is hidden by default
                sidebarContainer.classList.remove('show');
                sidebarContainer.classList.remove('collapsed');
                mainContent.classList.remove('expanded');
            } else {
                // Desktop view - remove mobile classes
                sidebarContainer.classList.remove('show');
            }
        });
    }

    setupWebSocket() {
        this.socket.on('connect', () => {
            console.log('Connected to playground server');
        });

        this.socket.on('market_update', (data) => {
            this.updateMarketData(data);
        });

        this.socket.on('portfolio_update', (data) => {
            this.updatePortfolioData(data);
        });
    }

    async loadFeature(featureId) {
        this.showLoading();
        
        // Update active state
        document.querySelectorAll('.feature-item').forEach(item => {
            item.classList.remove('active');
        });
        document.querySelector(`[data-feature="${featureId}"]`).classList.add('active');

        try {
            const response = await fetch(`/playground/demo/${featureId}`);
            const data = await response.json();
            
            this.hideWelcome();
            this.renderFeature(featureId, data);
            this.currentFeature = featureId;
        } catch (error) {
            console.error('Error loading feature:', error);
            this.showError('Failed to load demo. Please try again.');
        } finally {
            this.hideLoading();
        }
    }

    renderFeature(featureId, data) {
        const content = document.getElementById('demo-content');
        content.innerHTML = '';
        content.classList.remove('d-none');

        switch (featureId) {
            case 'risk_management':
                this.renderRiskManagement(content, data);
                break;
            case 'broker_integration':
                this.renderBrokerIntegration(content, data);
                break;
            case 'machine_learning':
                this.renderMachineLearning(content, data);
                break;
            case 'backtesting':
                this.renderBacktesting(content, data);
                break;
            case 'portfolio_optimization':
                this.renderPortfolioOptimization(content, data);
                break;
            default:
                this.renderGenericDemo(content, featureId, data);
        }

        content.classList.add('fade-in');
    }

    renderRiskManagement(container, data) {
        container.innerHTML = `
            <div class="demo-card">
                <div class="card-header">
                    <h4><i class="fas fa-shield-alt me-2"></i>Risk Management Dashboard</h4>
                </div>
                <div class="card-body">
                    <div class="row">
                        <div class="col-md-4">
                            <div class="metric-card">
                                <div class="metric-value negative">-${data.var_metrics.var_95}%</div>
                                <div class="metric-label">VaR (95%)</div>
                            </div>
                        </div>
                        <div class="col-md-4">
                            <div class="metric-card">
                                <div class="metric-value negative">-${data.var_metrics.var_99}%</div>
                                <div class="metric-label">VaR (99%)</div>
                            </div>
                        </div>
                        <div class="col-md-4">
                            <div class="metric-card">
                                <div class="metric-value negative">-${data.var_metrics.cvar_95}%</div>
                                <div class="metric-label">CVaR (95%)</div>
                            </div>
                        </div>
                    </div>
                    
                    <div class="row mt-4">
                        <div class="col-md-6">
                            <h5>Portfolio Drawdown</h5>
                            <canvas id="drawdownChart"></canvas>
                        </div>
                        <div class="col-md-6">
                            <h5>Correlation Matrix</h5>
                            <div class="correlation-matrix">
                                ${this.renderCorrelationMatrix(data.correlation_matrix)}
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;

        this.createDrawdownChart(data.drawdown_data);
    }

    renderBrokerIntegration(container, data) {
        container.innerHTML = `
            <div class="demo-card">
                <div class="card-header">
                    <h4><i class="fas fa-exchange-alt me-2"></i>Trading Interface</h4>
                </div>
                <div class="card-body">
                    <div class="row">
                        <div class="col-md-8">
                            <h5>Live Quotes</h5>
                            <div class="row">
                                ${Object.entries(data.quotes).map(([symbol, quote]) => `
                                    <div class="col-md-6 mb-3">
                                        <div class="quote-card">
                                            <div class="symbol-name">${symbol}</div>
                                            <div class="price-info">
                                                <div>
                                                    <span class="h5">₹${quote.last_price}</span>
                                                    <span class="small ${quote.change >= 0 ? 'positive' : 'negative'}">
                                                        ${quote.change >= 0 ? '+' : ''}${quote.change} (${quote.change_pct}%)
                                                    </span>
                                                </div>
                                                <div>
                                                    <button class="btn btn-success btn-trade btn-sm me-1" onclick="playground.placeOrder('${symbol}', 'BUY')">BUY</button>
                                                    <button class="btn btn-danger btn-trade btn-sm" onclick="playground.placeOrder('${symbol}', 'SELL')">SELL</button>
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                `).join('')}
                            </div>
                        </div>
                        <div class="col-md-4">
                            <div class="order-form">
                                <h5>Place Order</h5>
                                <form id="orderForm">
                                    <div class="mb-3">
                                        <label class="form-label">Symbol</label>
                                        <select class="form-select" id="orderSymbol">
                                            ${Object.keys(data.quotes).map(symbol => 
                                                `<option value="${symbol}">${symbol}</option>`
                                            ).join('')}
                                        </select>
                                    </div>
                                    <div class="mb-3">
                                        <label class="form-label">Quantity</label>
                                        <input type="number" class="form-control" id="orderQuantity" value="10">
                                    </div>
                                    <div class="mb-3">
                                        <label class="form-label">Order Type</label>
                                        <select class="form-select" id="orderType">
                                            <option value="MARKET">Market</option>
                                            <option value="LIMIT">Limit</option>
                                        </select>
                                    </div>
                                    <button type="submit" class="btn btn-primary w-100">Place Order</button>
                                </form>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;

        this.bindOrderForm();
    }

    renderMachineLearning(container, data) {
        container.innerHTML = `
            <div class="demo-card">
                <div class="card-header">
                    <h4><i class="fas fa-brain me-2"></i>ML Predictions Dashboard</h4>
                </div>
                <div class="card-body">
                    <div class="row">
                        <div class="col-md-3">
                            <div class="metric-card">
                                <div class="metric-value positive">${data.model_performance.directional_accuracy}%</div>
                                <div class="metric-label">Directional Accuracy</div>
                            </div>
                        </div>
                        <div class="col-md-3">
                            <div class="metric-card">
                                <div class="metric-value neutral">${data.model_performance.sharpe_ratio}</div>
                                <div class="metric-label">Sharpe Ratio</div>
                            </div>
                        </div>
                        <div class="col-md-3">
                            <div class="metric-card">
                                <div class="metric-value neutral">${data.model_performance.mae}</div>
                                <div class="metric-label">MAE</div>
                            </div>
                        </div>
                        <div class="col-md-3">
                            <div class="metric-card">
                                <div class="metric-value neutral">${data.model_performance.mse}</div>
                                <div class="metric-label">MSE</div>
                            </div>
                        </div>
                    </div>
                    
                    <div class="row mt-4">
                        <div class="col-md-8">
                            <h5>Price Predictions vs Actual</h5>
                            <canvas id="predictionChart"></canvas>
                        </div>
                        <div class="col-md-4">
                            <h5>Available Models</h5>
                            ${data.available_models.map(model => `
                                <div class="card mb-2">
                                    <div class="card-body p-3">
                                        <div class="d-flex justify-content-between">
                                            <strong>${model.name}</strong>
                                            <span class="badge bg-${model.status === 'trained' ? 'success' : 'warning'}">${model.status}</span>
                                        </div>
                                        <small class="text-muted">Accuracy: ${model.accuracy}%</small>
                                    </div>
                                </div>
                            `).join('')}
                        </div>
                    </div>
                </div>
            </div>
        `;

        this.createPredictionChart(data.prediction_data);
    }

    renderBacktesting(container, data) {
        container.innerHTML = `
            <div class="demo-card">
                <div class="card-header">
                    <h4><i class="fas fa-history me-2"></i>Backtest Results</h4>
                </div>
                <div class="card-body">
                    <div class="row">
                        <div class="col-md-3">
                            <div class="metric-card">
                                <div class="metric-value ${data.metrics.total_return >= 0 ? 'positive' : 'negative'}">${data.metrics.total_return}%</div>
                                <div class="metric-label">Total Return</div>
                            </div>
                        </div>
                        <div class="col-md-3">
                            <div class="metric-card">
                                <div class="metric-value neutral">${data.metrics.sharpe_ratio}</div>
                                <div class="metric-label">Sharpe Ratio</div>
                            </div>
                        </div>
                        <div class="col-md-3">
                            <div class="metric-card">
                                <div class="metric-value negative">${data.metrics.max_drawdown}%</div>
                                <div class="metric-label">Max Drawdown</div>
                            </div>
                        </div>
                        <div class="col-md-3">
                            <div class="metric-card">
                                <div class="metric-value positive">${data.metrics.win_rate}%</div>
                                <div class="metric-label">Win Rate</div>
                            </div>
                        </div>
                    </div>
                    
                    <div class="mt-4">
                        <h5>Portfolio Performance</h5>
                        <canvas id="performanceChart"></canvas>
                    </div>
                </div>
            </div>
        `;

        this.createPerformanceChart(data.performance_data);
    }

    renderGenericDemo(container, featureId, data) {
        container.innerHTML = `
            <div class="demo-card">
                <div class="card-header">
                    <h4><i class="fas fa-cog me-2"></i>${featureId.replace('_', ' ').toUpperCase()} Demo</h4>
                </div>
                <div class="card-body">
                    <div class="alert alert-info">
                        <i class="fas fa-info-circle me-2"></i>
                        This feature demo is coming soon! The backend functionality is fully implemented.
                    </div>
                    <pre class="bg-light p-3 rounded">${JSON.stringify(data, null, 2)}</pre>
                </div>
            </div>
        `;
    }

    // Chart creation methods
    createDrawdownChart(data) {
        const ctx = document.getElementById('drawdownChart').getContext('2d');
        this.charts.drawdown = new Chart(ctx, {
            type: 'line',
            data: {
                labels: data.dates.slice(-30), // Last 30 days
                datasets: [{
                    label: 'Drawdown %',
                    data: data.drawdown_pct.slice(-30),
                    borderColor: '#dc3545',
                    backgroundColor: 'rgba(220, 53, 69, 0.1)',
                    fill: true,
                    tension: 0.4
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: false,
                        ticks: {
                            callback: function(value) {
                                return value + '%';
                            }
                        }
                    }
                }
            }
        });
    }

    createPredictionChart(data) {
        const ctx = document.getElementById('predictionChart').getContext('2d');
        this.charts.prediction = new Chart(ctx, {
            type: 'line',
            data: {
                labels: data.dates,
                datasets: [
                    {
                        label: 'Actual Price',
                        data: data.actual_prices,
                        borderColor: '#28a745',
                        backgroundColor: 'transparent',
                        tension: 0.4
                    },
                    {
                        label: 'Predicted Price',
                        data: data.predicted_prices,
                        borderColor: '#007bff',
                        backgroundColor: 'transparent',
                        borderDash: [5, 5],
                        tension: 0.4
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: false
                    }
                }
            }
        });
    }

    createPerformanceChart(data) {
        const ctx = document.getElementById('performanceChart').getContext('2d');
        this.charts.performance = new Chart(ctx, {
            type: 'line',
            data: {
                labels: data.dates,
                datasets: [
                    {
                        label: 'Portfolio',
                        data: data.portfolio_values,
                        borderColor: '#007bff',
                        backgroundColor: 'transparent',
                        tension: 0.4
                    },
                    {
                        label: 'Benchmark',
                        data: data.benchmark_values,
                        borderColor: '#6c757d',
                        backgroundColor: 'transparent',
                        tension: 0.4
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: false,
                        ticks: {
                            callback: function(value) {
                                return '₹' + (value / 100000).toFixed(1) + 'L';
                            }
                        }
                    }
                }
            }
        });
    }

    renderCorrelationMatrix(data) {
        let html = '<table class="table table-sm">';
        html += '<thead><tr><th></th>';
        data.symbols.forEach(symbol => {
            html += `<th class="text-center">${symbol.substring(0, 3)}</th>`;
        });
        html += '</tr></thead><tbody>';
        
        data.symbols.forEach((symbol, i) => {
            html += `<tr><th>${symbol.substring(0, 3)}</th>`;
            data.data[i].forEach(corr => {
                const colorClass = corr > 0.7 ? 'correlation-high' : 
                                 corr > 0.4 ? 'correlation-medium' : 'correlation-low';
                html += `<td class="correlation-cell ${colorClass}">${corr}</td>`;
            });
            html += '</tr>';
        });
        html += '</tbody></table>';
        return html;
    }

    bindOrderForm() {
        document.getElementById('orderForm').addEventListener('submit', (e) => {
            e.preventDefault();
            const symbol = document.getElementById('orderSymbol').value;
            const quantity = document.getElementById('orderQuantity').value;
            const orderType = document.getElementById('orderType').value;
            
            this.placeOrder(symbol, 'BUY', quantity, orderType);
        });
    }

    async placeOrder(symbol, side, quantity = 10, orderType = 'MARKET') {
        try {
            const response = await fetch('/playground/place_order', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    symbol,
                    side,
                    quantity: parseInt(quantity),
                    order_type: orderType
                })
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.showSuccess(`Order placed: ${side} ${quantity} ${symbol}`);
            } else {
                this.showError(result.message || 'Order failed');
            }
        } catch (error) {
            console.error('Order error:', error);
            this.showError('Failed to place order');
        }
    }

    // Utility methods
    showLoading() {
        const modal = new bootstrap.Modal(document.getElementById('loadingModal'));
        modal.show();
    }

    hideLoading() {
        const modal = bootstrap.Modal.getInstance(document.getElementById('loadingModal'));
        if (modal) modal.hide();
    }

    hideWelcome() {
        document.getElementById('welcome-section').classList.add('d-none');
    }

    showSuccess(message) {
        this.showAlert(message, 'success');
    }

    showError(message) {
        this.showAlert(message, 'danger');
    }

    showAlert(message, type) {
        const alertHtml = `
            <div class="alert alert-${type} alert-dismissible fade show" role="alert">
                ${message}
                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            </div>
        `;
        
        const container = document.getElementById('demo-content');
        container.insertAdjacentHTML('afterbegin', alertHtml);
        
        // Auto-dismiss after 3 seconds
        setTimeout(() => {
            const alert = container.querySelector('.alert');
            if (alert) {
                const bsAlert = new bootstrap.Alert(alert);
                bsAlert.close();
            }
        }, 3000);
    }

    updateMarketData(data) {
        // Update market data in real-time
        console.log('Market update:', data);
    }

    updatePortfolioData(data) {
        // Update portfolio data in real-time
        console.log('Portfolio update:', data);
    }
}

// Initialize playground app
let playground;
document.addEventListener('DOMContentLoaded', () => {
    playground = new PlaygroundApp();
});