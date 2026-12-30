/** Shared by every page: API client, money, messages, receipts, refunds. */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

class ApiError extends Error {
    constructor(message, status) {
        super(message);
        this.status = status; // 0 when the server could not be reached
    }
}

const Api = {
    csrf: null,

    async request(method, path, data) {
        const write = method !== 'GET';
        if (write && !this.csrf) await this.refreshCsrf();
        let response = await this.send(method, path, data);
        if (response.status === 403 && (await response.clone().json().catch(() => ({}))).error?.includes('CSRF')) {
            await this.refreshCsrf();
            response = await this.send(method, path, data);
        }
        const body = await response.json().catch(() => ({}));
        if (response.status === 401 && !path.startsWith('/auth/')) {
            location.href = '/login';
        }
        if (!response.ok) throw new ApiError(body.error || 'The server did not answer properly. Try again.', response.status);
        if (body.csrf_token) this.csrf = body.csrf_token;
        return body.data;
    },

    async send(method, path, data) {
        try {
            const response = await fetch(`/api${path}`, {
                method,
                credentials: 'same-origin',
                headers: {
                    ...(data !== undefined && { 'Content-Type': 'application/json' }),
                    ...(this.csrf && { 'X-CSRF-Token': this.csrf }),
                },
                body: data === undefined ? undefined : JSON.stringify(data),
                signal: AbortSignal.timeout(15000),
            });
            document.body.classList.remove('offline');
            return response;
        } catch {
            document.body.classList.add('offline');
            throw new ApiError('No connection to the server.', 0);
        }
    },

    async refreshCsrf() {
        const body = await (await this.send('GET', '/csrf-token')).json();
        this.csrf = body.csrf_token;
    },

    get(path) { return this.request('GET', path); },
    post(path, data = {}) { return this.request('POST', path, data); },
    put(path, data) { return this.request('PUT', path, data); },
    delete(path) { return this.request('DELETE', path); },
};

let shop = JSON.parse($('#shop-data')?.textContent || '{}');

function setShop(config) {
    shop = config;
    $$('[data-shop-name]').forEach((el) => { el.textContent = config.shop_name; });
}

/* Money is handled in whole cents; the server has the final say on every total. */
const toCents = (amount) => Math.round(Number(amount) * 100);

function money(cents) {
    const [whole, fraction] = (Math.abs(cents) / 100).toFixed(2).split('.');
    return `${cents < 0 ? '−' : ''}${shop.currency_symbol}${whole.replace(/\B(?=(\d{3})+$)/g, ',')}.${fraction}`;
}

/** Mirrors the pricing in app/services/pricing.py. */
function priceOrder(itemsCents, discountPercent = 0) {
    const rate = Math.round(shop.tax_rate * 10000);
    const half = (n, d) => Math.floor((2 * n + d) / (2 * d));
    const discount = half(itemsCents * discountPercent, 100);
    const linesCents = itemsCents - discount;
    if (shop.prices_include_tax) {
        const tax = half(linesCents * rate, 10000 + rate);
        return { discount, subtotal: linesCents - tax, tax, total: linesCents };
    }
    const tax = half(linesCents * rate, 10000);
    return { discount, subtotal: linesCents, tax, total: linesCents + tax };
}

const taxName = (rate = shop.tax_rate) => `${shop.tax_label} ${Number((rate * 100).toFixed(2))}%`;

function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

const sectionName = (name) => (name === 'snack' ? 'Snacks' : title(name));
const photoUrl = (item) => (item.photo || (item.has_photo ? `/api/menu/${item.id}/photo` : ''));
const title = (text) => (text ? text.charAt(0).toUpperCase() + text.slice(1) : '');
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function shopTime(iso, options) {
    return new Intl.DateTimeFormat(undefined, { timeZone: shop.timezone, ...options }).format(new Date(iso));
}
const clockTime = (iso) => shopTime(iso, { hour: '2-digit', minute: '2-digit' });
const dateTime = (iso) => shopTime(iso, { dateStyle: 'medium', timeStyle: 'short' });

/** Today's date in the shop, as YYYY-MM-DD. */
function shopToday(offsetDays = 0) {
    const day = new Date(Date.now() + offsetDays * 86400000);
    return new Intl.DateTimeFormat('en-CA', { timeZone: shop.timezone, year: 'numeric', month: '2-digit', day: '2-digit' }).format(day);
}

let toastTimer;
function toast(message, kind = 'good') {
    const el = $('#toast');
    // A modal dialog covers the page, so the message has to sit inside it.
    ($$('dialog[open]').pop() || document.body).append(el);
    el.textContent = message;
    el.className = `toast ${kind}`;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, kind === 'bad' ? 7000 : 2500);
}

/** Run an action from a button: blocks double taps and reports errors. */
async function withButton(button, action) {
    if (button.disabled) return;
    button.disabled = true;
    try {
        await action();
    } catch (error) {
        toast(error.message, 'bad');
    } finally {
        button.disabled = false;
    }
}

function closeDialogs(event) {
    const button = event.target.closest('[data-close]');
    if (button) button.closest('dialog').close();
}
document.addEventListener('click', closeDialogs);

/* Receipts */

function receiptHtml(order) {
    const row = (left, right, cls = '') => `<div class="r-row ${cls}"><span>${esc(left)}</span><span>${esc(right)}</span></div>`;
    const cash = (amount) => money(toCents(amount));
    return `
        ${shop.logo_url ? `<img src="${esc(shop.logo_url)}" alt="">` : ''}
        <h2>${esc(shop.shop_name)}</h2>
        ${[shop.address, shop.phone, shop.email, shop.business_id].filter(Boolean).map((l) => `<p>${esc(l)}</p>`).join('')}
        <hr>
        <div class="r-call">${order.call}</div>
        ${row(`Order #${order.id}`, dateTime(order.created_at))}
        ${row(order.order_type === 'take-away' ? 'Take away' : 'Dine in', order.table_number ? `Table ${order.table_number}` : '')}
        ${order.customer_name ? row(order.customer_name, '') : ''}
        ${order.cashier ? row(`Served by ${order.cashier}`, '') : ''}
        <hr>
        ${order.items.map((i) => row(`${i.quantity} × ${title(i.name)}`, cash(i.line_total)) + [...i.options.map((o) => o.name), i.note].filter(Boolean).map((extra) => `<p class="r-note">${esc(extra)}</p>`).join('')).join('')}
        <hr>
        ${order.discount ? row(`Discount ${order.discount_percent}%`, cash(-order.discount)) : ''}
        ${row('Before tax', cash(order.subtotal))}
        ${row(taxName(order.tax_rate), cash(order.tax))}
        ${row('Total', cash(order.total), 'r-total')}
        ${row(title(order.payment_method), cash(order.amount_paid))}
        ${order.change_given ? row('Change', cash(order.change_given)) : ''}
        ${order.status === 'refunded' ? row(`Refunded ${dateTime(order.refunded_at)}`, cash(-order.total), 'r-total') : ''}
        ${shop.receipt_footer ? `<hr><p>${esc(shop.receipt_footer)}</p>` : ''}`;
}

async function printReceipt(order) {
    const el = $('#receipt');
    el.innerHTML = receiptHtml(order);
    await Promise.all($$('img', el).map((img) => img.decode().catch(() => img.remove())));
    window.print();
}

/* Order list with reprint and refund, used by the till and the back office */

const OrderList = {
    render(container, orders, { canRefund, emptyText, onChange }) {
        container.innerHTML = orders.length ? orders.map((o) => `
            <details class="order-row ${o.status}">
                <summary>
                    <span class="order-no">${o.id}</span>
                    <span class="order-what">${o.items.map((i) => `${i.quantity > 1 ? `${i.quantity} × ` : ''}${esc(title(i.name))}`).join(', ')}
                        <small>${clockTime(o.created_at)}, ${esc(o.payment_method)}${o.table_number ? `, table ${esc(o.table_number)}` : ''}${o.customer_name ? `, ${esc(o.customer_name)}` : ''}</small>
                    </span>
                    ${o.status === 'refunded' ? '<span class="tag bad">Refunded</span>' : ''}
                    <span class="order-total">${money(toCents(o.total))}</span>
                </summary>
                <div class="order-more">
                    <p>${o.items.filter((i) => i.options.length || i.note).map((i) => `${esc(title(i.name))}: ${esc([...i.options.map((x) => x.name), i.note].filter(Boolean).join(', '))}. `).join('')}${o.discount ? `${o.discount_percent}% discount. ` : ''}${dateTime(o.created_at)}${o.cashier ? `, sold by ${esc(o.cashier)}` : ''}${o.refunded_at ? `. Refunded ${dateTime(o.refunded_at)}${o.refunded_by ? ` by ${esc(o.refunded_by)}` : ''}${o.refund_reason ? `: ${esc(o.refund_reason)}` : ''}` : ''}</p>
                    <button type="button" class="btn" data-reprint="${o.id}">Print receipt</button>
                    ${canRefund && o.status === 'completed' ? `<button type="button" class="btn danger" data-refund="${o.id}">Refund</button>` : ''}
                </div>
            </details>`).join('') : `<p class="empty">${esc(emptyText)}</p>`;
        container.onclick = (event) => {
            const reprint = event.target.closest('[data-reprint]');
            const refund = event.target.closest('[data-refund]');
            const find = (id) => orders.find((o) => o.id === Number(id));
            if (reprint) printReceipt(find(reprint.dataset.reprint));
            if (refund) askRefund(find(refund.dataset.refund), onChange);
        };
    },
};

function askRefund(order, onDone) {
    const dialog = $('#refund-dialog');
    const how = order.payment_method === 'card'
        ? 'Send it back on the card terminal too. This only records it here.'
        : 'Give it back from the cash drawer.';
    $('#refund-text').textContent = `Refund ${money(toCents(order.total))} for order ${order.id}? ${how}`;
    const form = $('form', dialog);
    form.reset();
    form.onsubmit = (event) => {
        event.preventDefault();
        withButton($('[type=submit]', form), async () => {
            await Api.post(`/orders/${order.id}/refund`, { reason: form.reason.value });
            dialog.close();
            toast(`Order ${order.id} refunded`);
            onDone();
        });
    };
    dialog.showModal();
}

window.addEventListener('offline', () => document.body.classList.add('offline'));
window.addEventListener('online', () => document.body.classList.remove('offline'));

$$('[data-logout]').forEach((button) => button.addEventListener('click', () => withButton(button, async () => {
    await Api.post('/auth/logout');
    location.href = '/login';
})));
