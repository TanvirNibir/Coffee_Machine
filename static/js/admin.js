/**
 * Admin Dashboard - Modern POS System
 * Handles inventory management, menu management, and reporting
 */

let editingMenuItemId = null;

// Initialize on page load
document.addEventListener('DOMContentLoaded', async () => {
    await ApiClient.init();
    
    // Check if user is authenticated
    try {
        const userResponse = await ApiClient.get('/auth/me');
        if (!userResponse.success) {
            window.location.href = '/login';
            return;
        }
        
        // Load shop config for branding
        try {
            const configResponse = await ApiClient.get('/shop-config');
            if (configResponse.success) {
                applyBranding(configResponse.data);
            }
        } catch (error) {
            console.error('Failed to load shop config:', error);
        }
        
        loadDashboard();
        setupEventHandlers();
        setupMenuModal();
        
        // Auto-refresh every 30 seconds
        setInterval(loadDashboard, 30000);
    } catch (error) {
        console.error('Authentication check failed:', error);
        window.location.href = '/login';
    }
});

function applyBranding(config) {
    // Update document title
    if (config.shop_name) {
        document.title = `${config.shop_name} - Admin`;
    }
    
    // Update logo/text in admin header if exists
    const logoElement = document.querySelector('.admin-logo');
    if (logoElement && config.shop_name) {
        logoElement.textContent = `☕ ${config.shop_name} Admin`;
    }
    
    // Apply primary color as CSS variable
    if (config.primary_color) {
        document.documentElement.style.setProperty('--primary-color', config.primary_color);
    }
}

/**
 * Setup event handlers
 */
function setupEventHandlers() {
    const addResourcesBtn = document.getElementById('add-resources-btn');
    if (addResourcesBtn) {
        addResourcesBtn.addEventListener('click', addResources);
    }

    const addMenuItemBtn = document.getElementById('add-menu-item-btn');
    if (addMenuItemBtn) {
        addMenuItemBtn.addEventListener('click', () => {
            editingMenuItemId = null;
            showMenuModal();
        });
    }

    const cancelMenuItemBtn = document.getElementById('cancel-menu-item');
    if (cancelMenuItemBtn) {
        cancelMenuItemBtn.addEventListener('click', () => {
            Modal.hide('menu-item-modal');
        });
    }

    const menuItemForm = document.getElementById('menu-item-form');
    if (menuItemForm) {
        menuItemForm.addEventListener('submit', saveMenuItem);
    }
    
    // Export buttons
    const exportCsvBtn = document.getElementById('export-csv-btn');
    if (exportCsvBtn) {
        exportCsvBtn.addEventListener('click', () => exportReport('csv'));
    }
    
    const exportPdfBtn = document.getElementById('export-pdf-btn');
    if (exportPdfBtn) {
        exportPdfBtn.addEventListener('click', () => exportReport('pdf'));
    }
    
    // Shop settings form (manager only)
    const shopConfigForm = document.getElementById('shop-config-form');
    if (shopConfigForm) {
        shopConfigForm.addEventListener('submit', saveShopConfig);
        loadShopConfig();
    }
    
    // Logout button
    const logoutBtn = document.getElementById('logout-btn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', async () => {
            try {
                await ApiClient.post('/auth/logout', {});
                window.location.href = '/login';
            } catch (error) {
                console.error('Logout failed:', error);
                window.location.href = '/login';
            }
        });
    }
}

/**
 * Load dashboard data
 */
async function loadDashboard() {
    try {
        const response = await ApiClient.get('/reports/dashboard');
        if (response.success) {
            updateDashboardStats(response.data);
            updateInventoryDisplay(response.data.inventory);
        }
    } catch (error) {
        console.error('Error loading dashboard:', error);
    }

    await loadMenuItems();
    await loadTransactions();
}

/**
 * Update dashboard statistics
 */
function updateDashboardStats(data) {
    const todayRevenueEl = document.getElementById('today-revenue');
    const todayOrdersEl = document.getElementById('today-orders');
    const allTimeRevenueEl = document.getElementById('all-time-revenue');
    const allTimeOrdersEl = document.getElementById('all-time-orders');

    if (todayRevenueEl) todayRevenueEl.textContent = formatCurrency(data.today.revenue);
    if (todayOrdersEl) todayOrdersEl.textContent = data.today.transactions;
    if (allTimeRevenueEl) allTimeRevenueEl.textContent = formatCurrency(data.all_time.revenue);
    if (allTimeOrdersEl) allTimeOrdersEl.textContent = data.all_time.transactions;
}

/**
 * Update inventory display
 */
function updateInventoryDisplay(inventory) {
    const inventoryDisplay = document.getElementById('inventory-display');
    if (!inventoryDisplay) return;

    inventoryDisplay.innerHTML = `
        <div class="inventory-item-card">
            <div class="inventory-item-label">Water</div>
            <div class="inventory-item-value">
                ${inventory.water}
                <span class="inventory-item-unit">ml</span>
            </div>
        </div>
        <div class="inventory-item-card">
            <div class="inventory-item-label">Milk</div>
            <div class="inventory-item-value">
                ${inventory.milk}
                <span class="inventory-item-unit">ml</span>
            </div>
        </div>
        <div class="inventory-item-card">
            <div class="inventory-item-label">Coffee</div>
            <div class="inventory-item-value">
                ${inventory.coffee}
                <span class="inventory-item-unit">g</span>
            </div>
        </div>
    `;
}

/**
 * Add resources to inventory
 */
async function addResources() {
    const water = parseInt(document.getElementById('add-water').value) || 0;
    const milk = parseInt(document.getElementById('add-milk').value) || 0;
    const coffee = parseInt(document.getElementById('add-coffee').value) || 0;

    if (water === 0 && milk === 0 && coffee === 0) {
        MessageDisplay.show('error-message', 'Please enter at least one resource to add.');
        return;
    }

    const btn = document.getElementById('add-resources-btn');
    if (!btn) return;

    const originalText = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = '<span>Adding...</span>';

    try {
        const response = await ApiClient.post('/inventory/add', { water, milk, coffee });
        if (response.success) {
            MessageDisplay.show('success-message', response.message || 'Resources added successfully');
            updateInventoryDisplay(response.data);
            
            // Clear inputs
            document.getElementById('add-water').value = 0;
            document.getElementById('add-milk').value = 0;
            document.getElementById('add-coffee').value = 0;
        } else {
            throw new Error(response.error || 'Failed to add resources');
        }
    } catch (error) {
        MessageDisplay.show('error-message', `Error: ${error.message}`);
    } finally {
        btn.disabled = false;
        btn.innerHTML = originalText;
    }
}

/**
 * Load menu items for admin
 */
async function loadMenuItems() {
    const menuList = document.getElementById('menu-list');
    if (!menuList) return;

    menuList.innerHTML = '<div class="loading">Loading menu...</div>';

    try {
        const response = await ApiClient.get('/admin/menu');
        if (response.success) {
            displayMenuItems(response.data);
        } else {
            throw new Error(response.error || 'Failed to load menu');
        }
    } catch (error) {
        MessageDisplay.show('error-message', `Error loading menu: ${error.message}`);
        menuList.innerHTML = '<div class="error-message">Failed to load menu items.</div>';
    }
}

/**
 * Display menu items in admin view
 */
function displayMenuItems(items) {
    const menuList = document.getElementById('menu-list');
    if (!menuList) return;
    
    if (items.length === 0) {
        menuList.innerHTML = '<div class="loading">No menu items. Add one to get started!</div>';
        return;
    }

    menuList.innerHTML = items.map(item => `
        <div class="menu-item-admin-card">
            <div class="menu-item-admin-header">
                <div class="menu-item-admin-name">
                    ${capitalize(item.name)}
                    <span class="status-badge ${item.is_available ? 'available' : 'unavailable'}">
                        ${item.is_available ? 'Available' : 'Unavailable'}
                    </span>
                </div>
            </div>
            <div class="menu-item-admin-details">
                <div><strong>Category:</strong> ${capitalize(item.category || 'coffee')}</div>
                <div><strong>Ingredients:</strong> Water: ${item.water}ml | Milk: ${item.milk}ml | Coffee: ${item.coffee}g</div>
            </div>
            <div class="menu-item-admin-price">${formatCurrency(item.cost)}</div>
            <div class="menu-item-admin-actions">
                <button class="admin-btn admin-btn-primary" onclick="editMenuItem(${item.id})">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
                        <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path>
                    </svg>
                    Edit
                </button>
                <button class="admin-btn admin-btn-secondary" onclick="deleteMenuItem(${item.id})">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <polyline points="3 6 5 6 21 6"></polyline>
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                    </svg>
                    Delete
                </button>
            </div>
        </div>
    `).join('');
}

/**
 * Show menu item modal
 */
function showMenuModal() {
    const modalTitle = document.getElementById('modal-title');
    if (modalTitle) {
        modalTitle.textContent = editingMenuItemId ? 'Edit Menu Item' : 'Add Menu Item';
    }
    
    if (editingMenuItemId) {
        loadMenuItemForEdit(editingMenuItemId);
    } else {
        const form = document.getElementById('menu-item-form');
        if (form) form.reset();
        const itemId = document.getElementById('menu-item-id');
        if (itemId) itemId.value = '';
        const available = document.getElementById('menu-item-available');
        if (available) available.checked = true;
    }
    
    Modal.show('menu-item-modal');
}

/**
 * Setup menu modal
 */
function setupMenuModal() {
    Modal.initCloseHandlers('menu-item-modal');
}

/**
 * Load menu item for editing
 */
async function loadMenuItemForEdit(itemId) {
    try {
        const response = await ApiClient.get(`/menu/${itemId}`);
        if (response.success) {
            const item = response.data;
            const idField = document.getElementById('menu-item-id');
            const nameField = document.getElementById('menu-item-name');
            const categoryField = document.getElementById('menu-item-category');
            const waterField = document.getElementById('menu-item-water');
            const milkField = document.getElementById('menu-item-milk');
            const coffeeField = document.getElementById('menu-item-coffee');
            const costField = document.getElementById('menu-item-cost');
            const availableField = document.getElementById('menu-item-available');

            if (idField) idField.value = item.id;
            if (nameField) nameField.value = item.name;
            if (categoryField) categoryField.value = item.category || 'coffee';
            if (waterField) waterField.value = item.water;
            if (milkField) milkField.value = item.milk;
            if (coffeeField) coffeeField.value = item.coffee;
            if (costField) costField.value = item.cost;
            if (availableField) availableField.checked = item.is_available;
        }
    } catch (error) {
        MessageDisplay.show('error-message', `Error loading item: ${error.message}`);
    }
}

/**
 * Edit menu item
 */
async function editMenuItem(itemId) {
    editingMenuItemId = itemId;
    showMenuModal();
}

/**
 * Save menu item (create or update)
 */
async function saveMenuItem(e) {
    e.preventDefault();

    const itemId = document.getElementById('menu-item-id').value;
    const data = {
        name: document.getElementById('menu-item-name').value,
        category: document.getElementById('menu-item-category').value,
        water: parseInt(document.getElementById('menu-item-water').value),
        milk: parseInt(document.getElementById('menu-item-milk').value),
        coffee: parseInt(document.getElementById('menu-item-coffee').value),
        cost: parseFloat(document.getElementById('menu-item-cost').value),
        is_available: document.getElementById('menu-item-available').checked
    };

    const submitBtn = e.target.querySelector('button[type="submit"]');
    if (!submitBtn) return;

    const originalText = submitBtn.innerHTML;
    submitBtn.disabled = true;
    submitBtn.innerHTML = '<span>Saving...</span>';

    try {
        let response;
        if (itemId) {
            response = await ApiClient.put(`/admin/menu/${itemId}`, data);
        } else {
            response = await ApiClient.post('/admin/menu', data);
        }

        if (response.success) {
            MessageDisplay.show('success-message', response.message || 'Menu item saved successfully');
            Modal.hide('menu-item-modal');
            await loadMenuItems();
        } else {
            throw new Error(response.error || 'Failed to save menu item');
        }
    } catch (error) {
        MessageDisplay.show('error-message', `Error: ${error.message}`);
    } finally {
        submitBtn.disabled = false;
        submitBtn.innerHTML = originalText;
    }
}

/**
 * Delete menu item
 */
async function deleteMenuItem(itemId) {
    if (!confirm('Are you sure you want to delete this menu item? This action cannot be undone.')) {
        return;
    }

    try {
        const response = await ApiClient.delete(`/admin/menu/${itemId}`);
        if (response.success) {
            MessageDisplay.show('success-message', response.message || 'Menu item deleted successfully');
            await loadMenuItems();
        } else {
            throw new Error(response.error || 'Failed to delete menu item');
        }
    } catch (error) {
        MessageDisplay.show('error-message', `Error: ${error.message}`);
    }
}

/**
 * Load recent transactions
 */
async function loadTransactions() {
    const transactionsList = document.getElementById('transactions-list');
    if (!transactionsList) return;

    transactionsList.innerHTML = '<tr><td colspan="6" class="loading">Loading transactions...</td></tr>';

    try {
        const response = await ApiClient.get('/transactions?limit=50');
        if (response.success) {
            displayTransactions(response.data);
        } else {
            throw new Error(response.error || 'Failed to load transactions');
        }
    } catch (error) {
        transactionsList.innerHTML = `<tr><td colspan="6" class="error-message">Failed to load transactions: ${error.message}</td></tr>`;
    }
}

/**
 * Display transactions
 */
function displayTransactions(transactions) {
    const transactionsList = document.getElementById('transactions-list');
    if (!transactionsList) return;
    
    if (transactions.length === 0) {
        transactionsList.innerHTML = '<tr><td colspan="6" class="loading">No transactions yet.</td></tr>';
        return;
    }

    transactionsList.innerHTML = transactions.map(t => `
        <tr>
            <td>#${t.id}</td>
            <td><strong>${capitalize(t.menu_item)}</strong></td>
            <td>${formatCurrency(t.amount_paid - t.change_given)}</td>
            <td>${capitalize(t.payment_method)}</td>
            <td>${formatDate(t.created_at)}</td>
            <td>
                <span class="transaction-status ${t.status}">
                    ${capitalize(t.status)}
                </span>
            </td>
        </tr>
    `).join('');
}

/**
 * Load shop configuration
 */
async function loadShopConfig() {
    try {
        const response = await ApiClient.get('/shop-config');
        if (response.success) {
            const config = response.data;
            const shopNameEl = document.getElementById('shop-name');
            const primaryColorEl = document.getElementById('primary-color');
            const logoUrlEl = document.getElementById('logo-url');
            const currencySymbolEl = document.getElementById('currency-symbol');
            const shopAddressEl = document.getElementById('shop-address');
            const shopPhoneEl = document.getElementById('shop-phone');
            const shopEmailEl = document.getElementById('shop-email');
            const taxRateEl = document.getElementById('tax-rate');
            
            if (shopNameEl) shopNameEl.value = config.shop_name || '';
            if (primaryColorEl) primaryColorEl.value = config.primary_color || '#6F4E37';
            if (logoUrlEl) logoUrlEl.value = config.logo_url || '';
            if (currencySymbolEl) currencySymbolEl.value = config.currency_symbol || '$';
            if (shopAddressEl) shopAddressEl.value = config.address || '';
            if (shopPhoneEl) shopPhoneEl.value = config.phone || '';
            if (shopEmailEl) shopEmailEl.value = config.email || '';
            if (taxRateEl) taxRateEl.value = (config.tax_rate * 100).toFixed(2);
            
            // Show settings card only for managers
            const userResponse = await ApiClient.get('/auth/me');
            const shopSettingsCard = document.getElementById('shop-settings-card');
            if (userResponse.success && userResponse.data.role === 'manager' && shopSettingsCard) {
                shopSettingsCard.style.display = 'block';
            }
        }
    } catch (error) {
        console.error('Failed to load shop config:', error);
    }
}

/**
 * Save shop configuration
 */
async function saveShopConfig(e) {
    e.preventDefault();
    
    const submitBtn = e.target.querySelector('button[type="submit"]');
    if (!submitBtn) return;
    
    const originalText = submitBtn.textContent;
    submitBtn.disabled = true;
    submitBtn.textContent = 'Saving...';
    
    try {
        const taxRateEl = document.getElementById('tax-rate');
        const taxRate = taxRateEl ? parseFloat(taxRateEl.value) / 100 : 0.08;
        
        const shopNameEl = document.getElementById('shop-name');
        const primaryColorEl = document.getElementById('primary-color');
        const logoUrlEl = document.getElementById('logo-url');
        const currencySymbolEl = document.getElementById('currency-symbol');
        const shopAddressEl = document.getElementById('shop-address');
        const shopPhoneEl = document.getElementById('shop-phone');
        const shopEmailEl = document.getElementById('shop-email');
        
        const data = {
            shop_name: shopNameEl ? shopNameEl.value : '',
            primary_color: primaryColorEl ? primaryColorEl.value : '#6F4E37',
            logo_url: logoUrlEl ? logoUrlEl.value : '',
            currency_symbol: currencySymbolEl ? currencySymbolEl.value : '$',
            address: shopAddressEl ? shopAddressEl.value : '',
            phone: shopPhoneEl ? shopPhoneEl.value : '',
            email: shopEmailEl ? shopEmailEl.value : '',
            tax_rate: taxRate
        };
        
        const response = await ApiClient.put('/shop-config', data);
        if (response.success) {
            MessageDisplay.show('success-message', 'Shop settings saved successfully');
            applyBranding(response.data);
        } else {
            throw new Error(response.error || 'Failed to save settings');
        }
    } catch (error) {
        MessageDisplay.show('error-message', `Error: ${error.message}`);
    } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = originalText;
    }
}

/**
 * Export sales report
 */
async function exportReport(format) {
    try {
        const startDate = prompt('Start date (YYYY-MM-DD) or leave empty for all time:');
        const endDate = prompt('End date (YYYY-MM-DD) or leave empty for today:');
        
        if (startDate === null || endDate === null) {
            return; // User cancelled
        }
        
        // Build URL with query params
        const params = new URLSearchParams({ format: format });
        if (startDate && startDate.trim()) params.append('start_date', startDate.trim());
        if (endDate && endDate.trim()) params.append('end_date', endDate.trim());
        
        const url = `/api/reports/export?${params.toString()}`;
        
        // Use ApiClient for authenticated request, but handle blob response
        await ApiClient.ensureCsrfToken();
        const response = await fetch(url, {
            credentials: 'same-origin',
            headers: {
                'X-CSRF-Token': ApiClient.csrfToken || ''
            }
        });
        
        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));
            throw new Error(errorData.error || 'Export failed');
        }
        
        const blob = await response.blob();
        const downloadUrl = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = downloadUrl;
        link.download = `sales_report.${format}`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(downloadUrl);
        
        MessageDisplay.show('success-message', `${format.toUpperCase()} report downloaded successfully`);
    } catch (error) {
        MessageDisplay.show('error-message', `Export failed: ${error.message}`);
    }
}

/**
 * Capitalize first letter
 */
function capitalize(str) {
    if (!str) return '';
    return str.charAt(0).toUpperCase() + str.slice(1);
}
