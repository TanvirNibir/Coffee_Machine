/**
 * Modern POS System - Order Management
 * SIMPLIFIED AND WORKING VERSION
 */

let menuItems = [];
let cart = [];
let currentCategory = 'all';
let currentPaymentMethod = 'coins';
let orderType = 'dine-in';
let receiptNumber = 1;

const COIN_VALUES = {
    quarters: 0.25,
    dimes: 0.10,
    nickels: 0.05,
    pennies: 0.01
};

const TAX_RATE = 0.08;

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    console.log('🚀 POS System Initializing...');
    initializeDate();
    initializeReceiptNumber();
    setupEventListeners();
    loadMenu();
    console.log('✅ POS System Initialized');
});

function initializeDate() {
    const dateElement = document.getElementById('current-date');
    if (dateElement) {
        const now = new Date();
        const options = { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' };
        dateElement.textContent = now.toLocaleDateString('en-US', options);
    }
}

function initializeReceiptNumber() {
    const receiptElement = document.getElementById('receipt-number');
    if (receiptElement) {
        receiptNumber = Math.floor(Math.random() * 90000) + 10000;
        receiptElement.textContent = receiptNumber.toString().padStart(5, '0');
    }
}

function setupEventListeners() {
    // Category tabs
    document.querySelectorAll('.category-tab').forEach(tab => {
        tab.addEventListener('click', (e) => {
            document.querySelectorAll('.category-tab').forEach(t => t.classList.remove('active'));
            e.target.classList.add('active');
            currentCategory = e.target.dataset.category;
            filterMenu();
        });
    });

    // Search input
    const searchInput = document.getElementById('menu-search');
    if (searchInput) {
        searchInput.addEventListener('input', () => filterMenu());
    }

    // Order type toggle
    document.querySelectorAll('.order-type-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            document.querySelectorAll('.order-type-btn').forEach(b => b.classList.remove('active'));
            e.target.classList.add('active');
            orderType = e.target.dataset.type;
        });
    });

    // Payment method tabs
    document.querySelectorAll('.payment-method-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            document.querySelectorAll('.payment-method-btn').forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.payment-method-content').forEach(c => c.classList.remove('active'));
            e.target.classList.add('active');
            currentPaymentMethod = e.target.dataset.method;
            const paymentContent = document.getElementById(`${currentPaymentMethod}-payment`);
            if (paymentContent) paymentContent.classList.add('active');
            updatePaymentTotal();
        });
    });

    // Coin inputs
    ['quarters', 'dimes', 'nickels', 'pennies'].forEach(coin => {
        const input = document.getElementById(coin);
        if (input) input.addEventListener('input', updatePaymentTotal);
    });

    // Cash input
    const cashInput = document.getElementById('cash-amount');
    if (cashInput) cashInput.addEventListener('input', updatePaymentTotal);

    // Checkout button
    const checkoutBtn = document.getElementById('checkout-btn');
    if (checkoutBtn) {
        checkoutBtn.addEventListener('click', openPaymentModal);
    }

    // Payment modal
    Modal.initCloseHandlers('payment-modal');
    const submitOrderBtn = document.getElementById('submit-order');
    if (submitOrderBtn) submitOrderBtn.addEventListener('click', processPayment);
    const cancelOrderBtn = document.getElementById('cancel-order');
    if (cancelOrderBtn) {
        cancelOrderBtn.addEventListener('click', () => Modal.hide('payment-modal'));
    }
    
    // Receipt modal
    Modal.initCloseHandlers('receipt-modal');

    // SIMPLE EVENT DELEGATION - This is the key fix
    document.addEventListener('click', function(e) {
        console.log('🖱️ Global click detected on:', e.target, e.target.className, e.target.tagName);
        
        // Check if clicked on add button or its children
        let addBtn = e.target.closest('.menu-item-add-btn');
        
        // If we clicked directly on the button
        if (!addBtn && e.target.classList && e.target.classList.contains('menu-item-add-btn')) {
            addBtn = e.target;
        }
        
        // If we clicked on a span inside the button
        if (!addBtn && (e.target.tagName === 'SPAN' || e.target.tagName === 'span')) {
            addBtn = e.target.closest('.menu-item-add-btn');
        }
        
        if (addBtn) {
            console.log('✅ Add button found:', addBtn);
            console.log('   - Disabled?', addBtn.disabled);
            console.log('   - data-item-id:', addBtn.getAttribute('data-item-id'));
            
            if (!addBtn.disabled) {
                e.preventDefault();
                e.stopPropagation();
                const itemIdStr = addBtn.getAttribute('data-item-id');
                const itemId = parseInt(itemIdStr);
                console.log('   - Parsed itemId:', itemId);
                console.log('   - Current menuItems count:', menuItems.length);
                console.log('   - MenuItems:', menuItems.map(i => ({id: i.id, name: i.name})));
                
                if (itemId && !isNaN(itemId)) {
                    console.log('✅ Calling addToCart with itemId:', itemId);
                    addToCart(itemId);
                } else {
                    console.error('❌ Invalid itemId:', itemIdStr, 'parsed as:', itemId);
                }
            } else {
                console.log('⚠️ Button is disabled');
            }
            return;
        }

        // Quantity buttons
        const qtyBtn = e.target.closest('.quantity-btn');
        if (qtyBtn) {
            e.preventDefault();
            const itemId = parseInt(qtyBtn.getAttribute('data-item-id'));
            const action = qtyBtn.getAttribute('data-action');
            if (itemId && action) {
                updateQuantity(itemId, action === 'increase' ? 1 : -1);
            }
            return;
        }

        // Remove button
        const removeBtn = e.target.closest('.remove-item-btn');
        if (removeBtn) {
            e.preventDefault();
            const itemId = parseInt(removeBtn.getAttribute('data-item-id'));
            if (itemId) {
                removeFromCart(itemId);
            }
            return;
        }
    });
}

async function loadMenu() {
    const menuGrid = document.getElementById('menu-grid');
    if (!menuGrid) return;

    menuGrid.innerHTML = '<div class="loading">Loading menu...</div>';

    try {
        const response = await ApiClient.get('/menu');
        if (response.success) {
            menuItems = response.data;
            console.log('✅ Menu loaded:', menuItems.length, 'items');
            displayMenu(menuItems);
            updateTotalOrders();
        } else {
            throw new Error(response.error || 'Failed to load menu');
        }
    } catch (error) {
        console.error('❌ Error loading menu:', error);
        MessageDisplay.show('error-message', `Error: ${error.message}`);
        menuGrid.innerHTML = '<div class="error-message">Failed to load menu</div>';
    }
}

function displayMenu(items) {
    const menuGrid = document.getElementById('menu-grid');
    if (!menuGrid) return;
    
    if (items.length === 0) {
        menuGrid.innerHTML = '<div class="loading">No items available</div>';
        return;
    }

    console.log('📋 Displaying menu items:', items.map(i => ({id: i.id, name: i.name})));
    
    menuGrid.innerHTML = items.map(item => {
        const itemId = item.id;
        const isAvailable = item.is_available;
        const category = item.category || 'coffee';
        const imageUrl = getItemImage(category, item.name);
        const fallbackEmoji = getItemEmoji(category, item.name);
        
        return `
        <div class="menu-item-card ${!isAvailable ? 'unavailable' : ''}" data-category="${category}">
            <div class="menu-item-image" style="background: ${getCategoryGradient(category)}">
                <img src="${imageUrl}" alt="${capitalize(item.name)}" class="menu-item-img" 
                     onerror="this.onerror=null; this.style.display='none'; this.parentElement.innerHTML='<span style=\\'font-size: 4rem; color: rgba(255,255,255,0.9);\\'>${fallbackEmoji}</span>'">
            </div>
            <div class="menu-item-badge">${capitalize(category)}</div>
            <div class="menu-item-name">${capitalize(item.name)}</div>
            <div class="menu-item-price">${formatCurrency(item.cost)}</div>
            <button class="menu-item-add-btn" 
                    data-item-id="${itemId}"
                    type="button"
                    ${!isAvailable ? 'disabled' : ''}
                    aria-label="Add ${item.name} to cart">
                <span>+</span>
                <span>Add</span>
            </button>
        </div>
    `;
    }).join('');
    
    // Verify buttons were created
    setTimeout(() => {
        const allButtons = document.querySelectorAll('.menu-item-add-btn');
        console.log('🔘 Buttons created:', allButtons.length);
        allButtons.forEach(btn => {
            const btnId = btn.getAttribute('data-item-id');
            const btnDisabled = btn.disabled;
            console.log(`   Button ID: ${btnId}, Disabled: ${btnDisabled}`);
        });
    }, 100);
    
    console.log('✅ Menu displayed:', items.length, 'items');
}

function filterMenu() {
    const searchInput = document.getElementById('menu-search');
    const searchTerm = searchInput ? searchInput.value.toLowerCase() : '';
    
    const filtered = menuItems.filter(item => {
        const matchesCategory = currentCategory === 'all' || item.category === currentCategory;
        const matchesSearch = item.name.toLowerCase().includes(searchTerm);
        return matchesCategory && matchesSearch && item.is_available;
    });
    
    displayMenu(filtered);
}

async function addToCart(itemId) {
    console.log('🛒 addToCart called for item:', itemId, 'Type:', typeof itemId);
    console.log('🛒 Current menuItems:', menuItems);
    console.log('🛒 Looking for item with id:', itemId);
    
    itemId = parseInt(itemId);
    if (isNaN(itemId)) {
        console.error('❌ Invalid itemId:', itemId);
        return;
    }
    
    // Try both number and string comparison
    let item = menuItems.find(i => i.id === itemId);
    if (!item) {
        // Try string comparison
        item = menuItems.find(i => String(i.id) === String(itemId));
    }
    if (!item) {
        // Try loose comparison
        item = menuItems.find(i => i.id == itemId);
    }
    
    if (!item) {
        console.error('❌ Item not found:', itemId);
        console.error('   Available IDs:', menuItems.map(i => ({id: i.id, name: i.name, idType: typeof i.id})));
        MessageDisplay.show('error-message', `Item ${itemId} not found. Available: ${menuItems.map(i => i.id).join(', ')}`);
        return;
    }
    
    console.log('✅ Found item:', item.name, 'ID:', item.id);

    // Check availability
    try {
        const checkResponse = await ApiClient.get(`/menu/${itemId}/check`);
        if (!checkResponse.success || !checkResponse.available) {
            MessageDisplay.show('error-message', checkResponse.message || 'Item unavailable');
            return;
        }
    } catch (error) {
        console.error('❌ Availability check failed:', error);
        MessageDisplay.show('error-message', 'Error checking availability');
        return;
    }

    // Add to cart
    const existingItem = cart.find(c => c.id === itemId);
    if (existingItem) {
        existingItem.quantity += 1;
        console.log('➕ Updated quantity for existing item:', existingItem.name, 'x', existingItem.quantity);
    } else {
        const newCartItem = { ...item, quantity: 1 };
        cart.push(newCartItem);
        console.log('➕ Added new item to cart:', newCartItem.name);
    }

    console.log('🛒 Cart contents:', cart);
    console.log('🛒 Cart length:', cart.length);
    
    // Force UI update
    updateCart();
    
    // Verify cart was updated
    console.log('🔄 After updateCart, order-list innerHTML length:', document.getElementById('order-list')?.innerHTML.length || 0);
    
    MessageDisplay.show('success-message', `${capitalize(item.name)} added to cart`);
}

function removeFromCart(itemId) {
    cart = cart.filter(item => item.id !== itemId);
    updateCart();
}

function updateQuantity(itemId, change) {
    const item = cart.find(c => c.id === itemId);
    if (!item) return;

    item.quantity += change;
    if (item.quantity <= 0) {
        removeFromCart(itemId);
    } else {
        updateCart();
    }
}

function updateCart() {
    console.log('🔄 updateCart called');
    console.log('   Cart length:', cart.length);
    console.log('   Cart items:', cart.map(i => ({id: i.id, name: i.name, qty: i.quantity})));
    
    const orderList = document.getElementById('order-list');
    const checkoutBtn = document.getElementById('checkout-btn');
    
    if (!orderList) {
        console.error('❌ order-list element not found!');
        return;
    }
    
    console.log('   order-list element found:', orderList);
    
    if (cart.length === 0) {
        console.log('   Cart is empty, showing empty state');
        orderList.innerHTML = `
            <div class="empty-cart">
                <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                    <circle cx="9" cy="21" r="1"></circle>
                    <circle cx="20" cy="21" r="1"></circle>
                    <path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6"></path>
                </svg>
                <p>Your cart is empty</p>
                <span>Add items from the menu</span>
            </div>
        `;
        if (checkoutBtn) {
            checkoutBtn.disabled = true;
            console.log('   Checkout button disabled');
        }
    } else {
        console.log('   Rendering', cart.length, 'cart items');
        const cartHTML = cart.map(item => {
            const category = item.category || 'coffee';
            const imageUrl = getItemImage(category, item.name);
            const fallbackEmoji = getItemEmoji(category, item.name);
            
            const itemHTML = `
            <div class="order-item">
                <div class="order-item-image" style="background: ${getCategoryGradient(category)}">
                    <img src="${imageUrl}" alt="${capitalize(item.name)}" class="order-item-img"
                         onerror="this.onerror=null; this.style.display='none'; this.parentElement.innerHTML='<span style=\\'font-size: 2rem; color: rgba(255,255,255,0.9);\\'>${fallbackEmoji}</span>'">
                </div>
                <div class="order-item-details">
                    <div class="order-item-name">${capitalize(item.name)}</div>
                    <div class="order-item-info">${formatCurrency(item.cost)} each</div>
                </div>
                <div class="order-item-actions">
                    <div class="order-item-quantity">
                        <button class="quantity-btn" data-item-id="${item.id}" data-action="decrease">−</button>
                        <span>${item.quantity}</span>
                        <button class="quantity-btn" data-item-id="${item.id}" data-action="increase">+</button>
                    </div>
                    <div class="order-item-price">${formatCurrency(item.cost * item.quantity)}</div>
                    <button class="remove-item-btn" data-item-id="${item.id}" title="Remove">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M18 6L6 18M6 6l12 12"/>
                        </svg>
                    </button>
                </div>
            </div>
        `;
            console.log(`   Rendered item: ${item.name} x${item.quantity}`);
            return itemHTML;
        }).join('');
        
        orderList.innerHTML = cartHTML;
        console.log('   Cart HTML set, length:', cartHTML.length);
        
        if (checkoutBtn) {
            checkoutBtn.disabled = false;
            console.log('   Checkout button enabled');
        }
    }

    updatePaymentSummary();
    console.log('✅ updateCart completed');
}

function updatePaymentSummary() {
    const subtotal = cart.reduce((sum, item) => sum + (item.cost * item.quantity), 0);
    const tax = subtotal * TAX_RATE;
    const total = subtotal + tax;

    const subtotalEl = document.getElementById('subtotal');
    const taxEl = document.getElementById('tax');
    const totalEl = document.getElementById('order-total');

    if (subtotalEl) subtotalEl.textContent = formatCurrency(subtotal);
    if (taxEl) taxEl.textContent = formatCurrency(tax);
    if (totalEl) totalEl.textContent = formatCurrency(total);
}

function openPaymentModal() {
    if (cart.length === 0) {
        MessageDisplay.show('error-message', 'Cart is empty');
        return;
    }

    const summary = document.getElementById('payment-order-summary');
    if (!summary) return;

    const subtotal = cart.reduce((sum, item) => sum + (item.cost * item.quantity), 0);
    const tax = subtotal * TAX_RATE;
    const total = subtotal + tax;

    summary.innerHTML = cart.map(item => `
        <div style="display: flex; justify-content: space-between; padding: 0.5rem 0; border-bottom: 1px solid #e0e0e0;">
            <span>${capitalize(item.name)} x${item.quantity}</span>
            <span>${formatCurrency(item.cost * item.quantity)}</span>
        </div>
    `).join('') + `
        <div style="display: flex; justify-content: space-between; padding: 0.5rem 0; border-bottom: 1px solid #e0e0e0;">
            <span>Subtotal</span>
            <span>${formatCurrency(subtotal)}</span>
        </div>
        <div style="display: flex; justify-content: space-between; padding: 0.5rem 0; border-bottom: 1px solid #e0e0e0;">
            <span>Tax (8%)</span>
            <span>${formatCurrency(tax)}</span>
        </div>
        <div style="display: flex; justify-content: space-between; padding-top: 0.5rem; font-weight: 700; font-size: 1.1rem;">
            <span>Total</span>
            <span>${formatCurrency(total)}</span>
        </div>
    `;

    const requiredAmountEl = document.getElementById('required-amount');
    const cardAmountEl = document.getElementById('card-amount');
    if (requiredAmountEl) requiredAmountEl.textContent = formatCurrency(total);
    if (cardAmountEl) cardAmountEl.textContent = formatCurrency(total);
    
    // Reset inputs
    const quartersEl = document.getElementById('quarters');
    const dimesEl = document.getElementById('dimes');
    const nickelsEl = document.getElementById('nickels');
    const penniesEl = document.getElementById('pennies');
    const cashAmountEl = document.getElementById('cash-amount');
    if (quartersEl) quartersEl.value = 0;
    if (dimesEl) dimesEl.value = 0;
    if (nickelsEl) nickelsEl.value = 0;
    if (penniesEl) penniesEl.value = 0;
    if (cashAmountEl) cashAmountEl.value = '';
    
    currentPaymentMethod = 'coins';
    document.querySelectorAll('.payment-method-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.payment-method-content').forEach(c => c.classList.remove('active'));
    const coinsBtn = document.querySelector('[data-method="coins"]');
    const coinsPayment = document.getElementById('coins-payment');
    if (coinsBtn) coinsBtn.classList.add('active');
    if (coinsPayment) coinsPayment.classList.add('active');
    
    updatePaymentTotal();
    Modal.show('payment-modal');
}

function updatePaymentTotal() {
    let totalInserted = 0;

    if (currentPaymentMethod === 'coins') {
        const quarters = parseInt(document.getElementById('quarters')?.value || 0);
        const dimes = parseInt(document.getElementById('dimes')?.value || 0);
        const nickels = parseInt(document.getElementById('nickels')?.value || 0);
        const pennies = parseInt(document.getElementById('pennies')?.value || 0);
        totalInserted = (quarters * COIN_VALUES.quarters) + (dimes * COIN_VALUES.dimes) + 
                       (nickels * COIN_VALUES.nickels) + (pennies * COIN_VALUES.pennies);
    } else if (currentPaymentMethod === 'cash') {
        totalInserted = parseFloat(document.getElementById('cash-amount')?.value || 0);
    } else if (currentPaymentMethod === 'card') {
        const total = cart.reduce((sum, item) => sum + (item.cost * item.quantity), 0) * (1 + TAX_RATE);
        totalInserted = total;
    }

    const totalInsertedEl = document.getElementById('total-inserted');
    if (totalInsertedEl) totalInsertedEl.textContent = formatCurrency(totalInserted);

    const required = cart.reduce((sum, item) => sum + (item.cost * item.quantity), 0) * (1 + TAX_RATE);
    const change = totalInserted - required;

    const changeEl = document.getElementById('change-amount');
    if (changeEl) {
        changeEl.textContent = formatCurrency(Math.max(0, change));
        const changeRow = changeEl.closest('.change-row');
        if (changeRow) {
            changeRow.style.color = change >= 0 ? '#28a745' : '#dc3545';
        }
    }
}

async function processPayment() {
    if (cart.length === 0) return;

    const total = cart.reduce((sum, item) => sum + (item.cost * item.quantity), 0) * (1 + TAX_RATE);
    let amountPaid = 0;

    if (currentPaymentMethod === 'coins') {
        const quarters = parseInt(document.getElementById('quarters')?.value || 0);
        const dimes = parseInt(document.getElementById('dimes')?.value || 0);
        const nickels = parseInt(document.getElementById('nickels')?.value || 0);
        const pennies = parseInt(document.getElementById('pennies')?.value || 0);
        amountPaid = (quarters * COIN_VALUES.quarters) + (dimes * COIN_VALUES.dimes) + 
                    (nickels * COIN_VALUES.nickels) + (pennies * COIN_VALUES.pennies);
    } else if (currentPaymentMethod === 'cash') {
        amountPaid = parseFloat(document.getElementById('cash-amount')?.value || 0);
    } else if (currentPaymentMethod === 'card') {
        amountPaid = total;
    }

    if (amountPaid < total) {
        MessageDisplay.show('error-message', 'Insufficient payment');
        return;
    }

    const submitBtn = document.getElementById('submit-order');
    if (!submitBtn) return;

    const originalText = submitBtn.textContent;
    submitBtn.disabled = true;
    submitBtn.textContent = 'Processing...';

    try {
        const allOrderPromises = [];
        for (const item of cart) {
            for (let i = 0; i < item.quantity; i++) {
                allOrderPromises.push(
                    ApiClient.post('/order', {
                        menu_item_id: item.id,
                        amount_paid: item.cost,
                        payment_method: currentPaymentMethod
                    })
                );
            }
        }
        
        const results = await Promise.all(allOrderPromises);
        const allSuccess = results.every(r => r.success);

        if (allSuccess) {
            const change = amountPaid - total;
            
            // Generate and show receipt
            const receiptData = {
                receiptNumber: receiptNumber,
                items: [...cart], // Copy cart before clearing
                subtotal: cart.reduce((sum, item) => sum + (item.cost * item.quantity), 0),
                tax: cart.reduce((sum, item) => sum + (item.cost * item.quantity), 0) * TAX_RATE,
                total: total,
                amountPaid: amountPaid,
                change: change,
                paymentMethod: currentPaymentMethod,
                orderType: orderType,
                customerName: document.getElementById('customer-name')?.value || '',
                tableNumber: document.getElementById('table-number')?.value || '',
                date: new Date()
            };
            
            showReceipt(receiptData);
            
            MessageDisplay.show('success-message', 
                `Order completed! ${change > 0 ? `Change: ${formatCurrency(change)}` : 'Thank you!'} ☕`);
            
            cart = [];
            updateCart();
            Modal.hide('payment-modal');
            
            receiptNumber++;
            const receiptEl = document.getElementById('receipt-number');
            if (receiptEl) receiptEl.textContent = receiptNumber.toString().padStart(5, '0');
            
            const customerNameEl = document.getElementById('customer-name');
            const tableNumberEl = document.getElementById('table-number');
            if (customerNameEl) customerNameEl.value = '';
            if (tableNumberEl) tableNumberEl.value = '';
            
            setTimeout(() => loadMenu(), 1000);
        } else {
            throw new Error('Some items could not be processed');
        }
    } catch (error) {
        console.error('❌ Payment failed:', error);
        MessageDisplay.show('error-message', `Payment failed: ${error.message}`);
    } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = originalText;
    }
}

function updateTotalOrders() {
    const totalOrdersElement = document.getElementById('total-orders');
    if (totalOrdersElement) totalOrdersElement.textContent = '0';
}

function capitalize(str) {
    if (!str) return '';
    return str.charAt(0).toUpperCase() + str.slice(1);
}

/**
 * Get image URL for menu item based on category and name
 * Uses Unsplash for high-quality food images
 */
function getItemImage(category, name) {
    const nameLower = name.toLowerCase();
    const searchTerm = nameLower.replace(/\s+/g, '-');
    
    // Use Unsplash Source API for images
    // Format: https://source.unsplash.com/400x300/?{search-term}
    
    if (category === 'coffee') {
        if (nameLower.includes('espresso')) {
            return 'https://images.unsplash.com/photo-1510591509098-f4fdc6d0ff04?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('latte')) {
            return 'https://images.unsplash.com/photo-1461023058943-07fcbe16d735?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('cappuccino')) {
            return 'https://images.unsplash.com/photo-1572442388796-11668a67e53d?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('americano')) {
            return 'https://images.unsplash.com/photo-1497935586351-b67a49e012bf?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('mocha')) {
            return 'https://images.unsplash.com/photo-1517487881594-2787fef5ebf7?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('macchiato')) {
            return 'https://images.unsplash.com/photo-1509042239860-f550ce710b93?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('flat white')) {
            return 'https://images.unsplash.com/photo-1517487881594-2787fef5ebf7?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('iced')) {
            return 'https://images.unsplash.com/photo-1461023058943-07fcbe16d735?w=400&h=300&fit=crop';
        }
        return 'https://images.unsplash.com/photo-1497935586351-b67a49e012bf?w=400&h=300&fit=crop';
    } else if (category === 'tea') {
        if (nameLower.includes('chai')) {
            return 'https://images.unsplash.com/photo-1544787219-7f47ccb76574?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('green')) {
            return 'https://images.unsplash.com/photo-1556679343-c7306c1976bc?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('black')) {
            return 'https://images.unsplash.com/photo-1556679343-c7306c1976bc?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('earl')) {
            return 'https://images.unsplash.com/photo-1556679343-c7306c1976bc?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('herbal')) {
            return 'https://images.unsplash.com/photo-1556679343-c7306c1976bc?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('iced')) {
            return 'https://images.unsplash.com/photo-1556679343-c7306c1976bc?w=400&h=300&fit=crop';
        }
        return 'https://images.unsplash.com/photo-1556679343-c7306c1976bc?w=400&h=300&fit=crop';
    } else if (category === 'snack') {
        if (nameLower.includes('croissant')) {
            return 'https://images.unsplash.com/photo-1555507036-ab1f4038808a?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('muffin')) {
            return 'https://images.unsplash.com/photo-1607958996333-41aef7caefaa?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('bagel')) {
            return 'https://images.unsplash.com/photo-1586444248902-2f64eddc13df?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('cookie')) {
            return 'https://images.unsplash.com/photo-1499636136210-6f4ee915583e?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('sandwich')) {
            return 'https://images.unsplash.com/photo-1539252554453-80ab65ce3586?w=400&h=300&fit=crop';
        }
        if (nameLower.includes('brownie')) {
            return 'https://images.unsplash.com/photo-1606313564200-e75d5e30476c?w=400&h=300&fit=crop';
        }
        return 'https://images.unsplash.com/photo-1555507036-ab1f4038808a?w=400&h=300&fit=crop';
    }
    return 'https://images.unsplash.com/photo-1497935586351-b67a49e012bf?w=400&h=300&fit=crop';
}

/**
 * Get gradient color for category (fallback background)
 */
function getCategoryGradient(category) {
    if (category === 'coffee') {
        return 'linear-gradient(135deg, #6F4E37 0%, #8B6F47 50%, #C9A961 100%)';
    } else if (category === 'tea') {
        return 'linear-gradient(135deg, #7FB069 0%, #9FC87A 50%, #B5D99C 100%)';
    } else if (category === 'snack') {
        return 'linear-gradient(135deg, #D4A574 0%, #E8D5B7 50%, #F5E6D3 100%)';
    }
    return 'linear-gradient(135deg, #6F4E37 0%, #C9A961 100%)';
}

/**
 * Get emoji fallback if image fails to load
 */
function getItemEmoji(category, name) {
    const nameLower = name.toLowerCase();
    if (category === 'coffee') return '☕';
    if (category === 'tea') return '🫖';
    if (category === 'snack') {
        if (nameLower.includes('croissant')) return '🥐';
        if (nameLower.includes('muffin')) return '🧁';
        if (nameLower.includes('bagel')) return '🥯';
        if (nameLower.includes('cookie')) return '🍪';
        if (nameLower.includes('sandwich')) return '🥪';
        if (nameLower.includes('brownie')) return '🍫';
        return '🍰';
    }
    return '☕';
}

/**
 * Show receipt after payment
 */
function showReceipt(receiptData) {
    const receiptContent = document.getElementById('receipt-content');
    if (!receiptContent) return;
    
    const dateStr = receiptData.date.toLocaleDateString('en-US', {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
    });
    
    receiptContent.innerHTML = `
        <div class="receipt">
            <div class="receipt-header">
                <h2 class="receipt-title">☕ COFFEE MACHINE</h2>
                <p class="receipt-address">123 Coffee Street, City, State 12345</p>
                <p class="receipt-phone">Phone: (555) 123-4567</p>
            </div>
            
            <div class="receipt-divider"></div>
            
            <div class="receipt-info">
                <div class="receipt-row">
                    <span>Receipt #:</span>
                    <span>${receiptData.receiptNumber.toString().padStart(5, '0')}</span>
                </div>
                <div class="receipt-row">
                    <span>Date:</span>
                    <span>${dateStr}</span>
                </div>
                ${receiptData.customerName ? `
                <div class="receipt-row">
                    <span>Customer:</span>
                    <span>${receiptData.customerName}</span>
                </div>
                ` : ''}
                ${receiptData.tableNumber ? `
                <div class="receipt-row">
                    <span>Table:</span>
                    <span>${receiptData.tableNumber}</span>
                </div>
                ` : ''}
                <div class="receipt-row">
                    <span>Order Type:</span>
                    <span>${receiptData.orderType === 'dine-in' ? 'Dine In' : 'Take Away'}</span>
                </div>
            </div>
            
            <div class="receipt-divider"></div>
            
            <div class="receipt-items">
                <div class="receipt-items-header">
                    <span>Item</span>
                    <span>Qty</span>
                    <span>Price</span>
                </div>
                ${receiptData.items.map(item => `
                    <div class="receipt-item">
                        <span class="receipt-item-name">${capitalize(item.name)}</span>
                        <span class="receipt-item-qty">${item.quantity}</span>
                        <span class="receipt-item-price">${formatCurrency(item.cost * item.quantity)}</span>
                    </div>
                `).join('')}
            </div>
            
            <div class="receipt-divider"></div>
            
            <div class="receipt-totals">
                <div class="receipt-total-row">
                    <span>Subtotal:</span>
                    <span>${formatCurrency(receiptData.subtotal)}</span>
                </div>
                <div class="receipt-total-row">
                    <span>Tax (8%):</span>
                    <span>${formatCurrency(receiptData.tax)}</span>
                </div>
                <div class="receipt-total-row receipt-total-final">
                    <span>Total:</span>
                    <span>${formatCurrency(receiptData.total)}</span>
                </div>
            </div>
            
            <div class="receipt-divider"></div>
            
            <div class="receipt-payment">
                <div class="receipt-payment-row">
                    <span>Payment Method:</span>
                    <span>${capitalize(receiptData.paymentMethod)}</span>
                </div>
                <div class="receipt-payment-row">
                    <span>Amount Paid:</span>
                    <span>${formatCurrency(receiptData.amountPaid)}</span>
                </div>
                ${receiptData.change > 0 ? `
                <div class="receipt-payment-row">
                    <span>Change:</span>
                    <span>${formatCurrency(receiptData.change)}</span>
                </div>
                ` : ''}
            </div>
            
            <div class="receipt-divider"></div>
            
            <div class="receipt-footer">
                <p>Thank you for your visit!</p>
                <p>Have a great day! ☕</p>
            </div>
        </div>
    `;
    
    Modal.show('receipt-modal');
    
    // Setup receipt modal buttons
    const printBtn = document.getElementById('print-receipt-btn');
    const closeBtn = document.getElementById('close-receipt-btn');
    
    if (printBtn) {
        printBtn.onclick = () => printReceipt();
    }
    
    if (closeBtn) {
        closeBtn.onclick = () => Modal.hide('receipt-modal');
    }
}

/**
 * Print receipt
 */
function printReceipt() {
    const receiptContent = document.getElementById('receipt-content');
    if (!receiptContent) return;
    
    // Create a new window for printing
    const printWindow = window.open('', '_blank');
    printWindow.document.write(`
        <!DOCTYPE html>
        <html>
        <head>
            <title>Receipt</title>
            <style>
                @media print {
                    @page {
                        size: 80mm auto;
                        margin: 0;
                    }
                    body {
                        margin: 0;
                        padding: 10px;
                        font-family: 'Courier New', monospace;
                    }
                }
                body {
                    font-family: 'Courier New', monospace;
                    font-size: 12px;
                    width: 80mm;
                    margin: 0 auto;
                    padding: 10px;
                }
                .receipt {
                    width: 100%;
                }
                .receipt-header {
                    text-align: center;
                    margin-bottom: 10px;
                }
                .receipt-title {
                    font-size: 18px;
                    font-weight: bold;
                    margin: 5px 0;
                }
                .receipt-address, .receipt-phone {
                    font-size: 10px;
                    margin: 2px 0;
                }
                .receipt-divider {
                    border-top: 1px dashed #000;
                    margin: 10px 0;
                }
                .receipt-row {
                    display: flex;
                    justify-content: space-between;
                    margin: 5px 0;
                    font-size: 11px;
                }
                .receipt-items-header {
                    display: flex;
                    justify-content: space-between;
                    font-weight: bold;
                    margin-bottom: 5px;
                    font-size: 11px;
                }
                .receipt-item {
                    display: flex;
                    justify-content: space-between;
                    margin: 3px 0;
                    font-size: 11px;
                }
                .receipt-item-name {
                    flex: 1;
                }
                .receipt-item-qty {
                    margin: 0 10px;
                }
                .receipt-total-row {
                    display: flex;
                    justify-content: space-between;
                    margin: 5px 0;
                    font-size: 12px;
                }
                .receipt-total-final {
                    font-weight: bold;
                    font-size: 14px;
                    border-top: 1px solid #000;
                    padding-top: 5px;
                    margin-top: 10px;
                }
                .receipt-footer {
                    text-align: center;
                    margin-top: 15px;
                    font-size: 10px;
                }
            </style>
        </head>
        <body>
            ${receiptContent.innerHTML}
        </body>
        </html>
    `);
    printWindow.document.close();
    
    // Wait for content to load, then print
    setTimeout(() => {
        printWindow.focus();
        printWindow.print();
        // Optionally close after printing
        // printWindow.close();
    }, 250);
}

// Make functions globally accessible
window.addToCart = addToCart;
window.updateQuantity = updateQuantity;
window.removeFromCart = removeFromCart;
