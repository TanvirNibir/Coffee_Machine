/**
 * Core application utilities and API client
 * Production-ready JavaScript for Coffee Machine Store Application
 */

const API_BASE = '/api';
const WRITE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

/**
 * API client with error handling
 */
class ApiClient {
    static csrfToken = null;
    static adminToken = null;

    static async init() {
        await this.ensureCsrfToken();
    }

    static setAdminToken(token) {
        this.adminToken = token;
    }

    static async ensureCsrfToken() {
        if (this.csrfToken) return;
        try {
            const response = await fetch(`${API_BASE}/csrf-token`, { credentials: 'same-origin' });
            const data = await response.json();
            if (response.ok && data.success) {
                this.csrfToken = data.csrf_token;
            } else {
                throw new Error(data.error || 'Unable to fetch CSRF token');
            }
        } catch (error) {
            console.error('Failed to initialize CSRF token:', error);
            // Don't throw - some endpoints might not need CSRF
        }
    }

    static async request(endpoint, options = {}) {
        const url = `${API_BASE}${endpoint}`;
        const method = (options.method || 'GET').toUpperCase();

        if (WRITE_METHODS.has(method)) {
            await this.ensureCsrfToken();
        }

        const config = {
            credentials: 'same-origin',
            headers: {
                'Content-Type': 'application/json',
                ...(WRITE_METHODS.has(method) && this.csrfToken ? { 'X-CSRF-Token': this.csrfToken } : {}),
                ...options.headers
            },
            ...options
        };

        try {
            const response = await fetch(url, config);
            
            // Handle non-JSON responses (like file downloads)
            const contentType = response.headers.get('content-type');
            if (contentType && contentType.includes('application/json')) {
                const data = await response.json();
                
                if (!response.ok) {
                    // If CSRF token expired, try to refresh and retry once
                    if (response.status === 403 && data.error && data.error.includes('CSRF')) {
                        this.csrfToken = null;
                        await this.ensureCsrfToken();
                        if (WRITE_METHODS.has(method) && this.csrfToken) {
                            config.headers['X-CSRF-Token'] = this.csrfToken;
                            const retryResponse = await fetch(url, config);
                            const retryData = await retryResponse.json();
                            if (!retryResponse.ok) {
                                throw new Error(retryData.error || `HTTP error! status: ${retryResponse.status}`);
                            }
                            return retryData;
                        }
                    }
                    throw new Error(data.error || `HTTP error! status: ${response.status}`);
                }
                
                return data;
            } else {
                // Return response for non-JSON (e.g., file downloads)
                if (!response.ok) {
                    throw new Error(`HTTP error! status: ${response.status}`);
                }
                return response;
            }
        } catch (error) {
            console.error('API request failed:', error);
            throw error;
        }
    }

    static async get(endpoint) {
        return this.request(endpoint, { method: 'GET' });
    }

    static async post(endpoint, data) {
        return this.request(endpoint, {
            method: 'POST',
            body: JSON.stringify(data)
        });
    }

    static async put(endpoint, data) {
        return this.request(endpoint, {
            method: 'PUT',
            body: JSON.stringify(data)
        });
    }

    static async delete(endpoint) {
        return this.request(endpoint, { method: 'DELETE' });
    }
}

/**
 * Message display utilities
 */
class MessageDisplay {
    static show(elementId, message, type = 'error') {
        const element = document.getElementById(elementId);
        if (!element) return;

        // Clear previous content and add icon
        const icon = type === 'error' ? '✕' : '✓';
        element.innerHTML = `<span class="toast-icon">${icon}</span><span class="toast-message">${message}</span>`;
        element.className = type === 'error' ? 'pos-message error-message' : 'pos-message success-message';
        element.style.display = 'flex';
        element.style.alignItems = 'center';
        element.style.gap = '0.75rem';

        // Add animation
        element.style.animation = 'slideIn 0.3s ease';
        
        // Auto-hide after 5 seconds with fade out
        setTimeout(() => {
            element.style.animation = 'slideOut 0.3s ease';
            setTimeout(() => {
                element.style.display = 'none';
            }, 300);
        }, 5000);
    }

    static hide(elementId) {
        const element = document.getElementById(elementId);
        if (element) {
            element.style.animation = 'slideOut 0.3s ease';
            setTimeout(() => {
                element.style.display = 'none';
            }, 300);
        }
    }
}

/**
 * Modal utilities
 */
class Modal {
    static show(modalId) {
        const modal = document.getElementById(modalId);
        if (modal) {
            modal.style.display = 'block';
            document.body.style.overflow = 'hidden';
        }
    }

    static hide(modalId) {
        const modal = document.getElementById(modalId);
        if (modal) {
            modal.style.display = 'none';
            document.body.style.overflow = 'auto';
        }
    }

    static initCloseHandlers(modalId) {
        const modal = document.getElementById(modalId);
        if (!modal) return;

        // Close on X click
        const closeBtn = modal.querySelector('.close-modal');
        if (closeBtn) {
            closeBtn.addEventListener('click', () => this.hide(modalId));
        }

        // Close on outside click
        modal.addEventListener('click', (e) => {
            if (e.target === modal) {
                this.hide(modalId);
            }
        });

        // Close on Escape key
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && modal.style.display === 'block') {
                this.hide(modalId);
            }
        });
    }
}

/**
 * Format currency
 */
function formatCurrency(amount) {
    return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD'
    }).format(amount);
}

/**
 * Format date
 */
function formatDate(dateString) {
    const date = new Date(dateString);
    return new Intl.DateTimeFormat('en-US', {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
    }).format(date);
}

// Export for use in other scripts
window.ApiClient = ApiClient;
window.MessageDisplay = MessageDisplay;
window.Modal = Modal;
window.formatCurrency = formatCurrency;
window.formatDate = formatDate;

// Initialize shared client state on load
document.addEventListener('DOMContentLoaded', () => {
    ApiClient.init().catch((err) => console.error('CSRF init failed', err));
});

