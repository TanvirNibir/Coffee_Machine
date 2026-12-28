/** The till: pick items, adjust them, take payment, print. */
(() => {
    const SAVED = 'till-order-2';
    const HELD = 'till-held-2';
    const NOTES = [500, 1000, 2000, 5000, 10000, 20000]; // cents
    const isManager = Boolean($('a[href="/admin"]'));
    const calm = matchMedia('(prefers-reduced-motion: reduce)');

    let menu = [];
    let groups = []; // sizes, milk, extras
    let section = 'all';
    let order = read(sessionStorage, SAVED) || newOrder();
    let held = read(localStorage, HELD) || [];
    let open = -1; // the ticket line showing its choices
    let method = 'card';
    let given = ''; // what was typed on the keypad
    let fresh = false; // the next digit replaces a quick amount
    let lastSale = null;
    let cleared = null; // the last cleared order, for undo

    function newOrder() {
        // The ref makes a retry after a lost connection safe: the server stores it once.
        const ref = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join('');
        return { ref, type: 'dine-in', name: '', table: '', discount: 0, lines: [] };
    }
    function read(storage, key) {
        try { return JSON.parse(storage.getItem(key)); } catch { return null; }
    }
    function save() {
        try {
            sessionStorage.setItem(SAVED, JSON.stringify(order));
            localStorage.setItem(HELD, JSON.stringify(held));
        } catch { /* private mode: works until the page is closed */ }
    }

    /* Menu */

    async function loadMenu() {
        [menu, groups] = await Promise.all([Api.get('/menu'), Api.get('/options'), Api.get('/shop-config').then(setShop)]);
        if (reconcile(order)) toast('The menu changed, so part of this order was removed. Check it.', 'bad');
        if (cleared) reconcile(cleared);
        renderSections();
        changed();
    }

    /** Drop items and choices that no longer exist. Returns whether anything was dropped. */
    function reconcile(target) {
        const before = JSON.stringify(target.lines);
        const ids = new Set(groups.flatMap((g) => g.options.map((o) => o.id)));
        target.lines = target.lines.filter((line) => menu.some((item) => item.id === line.id));
        target.lines.forEach((line) => { line.options = line.options.filter((id) => ids.has(id)); });
        return JSON.stringify(target.lines) !== before;
    }

    const itemOf = (line) => menu.find((item) => item.id === line.id);
    const groupsFor = (item) => groups.filter((g) => g.sections.includes(item.category) && (!g.only_with_milk || item.milk > 0));
    const countOf = (id) => order.lines.filter((line) => line.id === id).reduce((sum, line) => sum + line.quantity, 0);
    const optionsOf = (line) => groups.flatMap((g) => g.options).filter((o) => line.options.includes(o.id));
    const unitPrice = (line) => optionsOf(line).reduce((sum, o) => sum + toCents(o.price), toCents(itemOf(line).cost));
    const itemsTotal = (of = order) => of.lines.reduce((sum, line) => sum + unitPrice(line) * line.quantity, 0);
    const totals = (of = order) => priceOrder(itemsTotal(of), of.discount);
    const pieces = () => order.lines.reduce((sum, line) => sum + line.quantity, 0);
    /** The first answer counts as normal. It is only written down when it costs extra. */
    const usual = (item) => groupsFor(item).filter((g) => !g.multiple && g.options[0].price > 0).map((g) => g.options[0].id);

    function sections() {
        const first = ['coffee', 'tea', 'snack'];
        const found = [...new Set(menu.map((item) => item.category))];
        return found.sort((a, b) => (first.indexOf(a) + 1 || 99) - (first.indexOf(b) + 1 || 99) || a.localeCompare(b));
    }
    const popular = () => menu.filter((item) => item.sold > 0).sort((a, b) => b.sold - a.sold).slice(0, 10);

    function renderSections() {
        const all = [{ id: 'all', name: 'All', pic: { image: 'cappuccino' } }];
        if (popular().length > 3) all.push({ id: '*', name: 'Popular', pic: popular()[0] });
        sections().forEach((name) => all.push({ id: name, name: name === 'snack' ? 'Snacks' : title(name), pic: menu.find((i) => i.category === name && !i.sold_out) || menu.find((i) => i.category === name) }));
        if (!all.some((s) => s.id === section)) section = 'all';
        $('#tabs').innerHTML = all.map((s) => `<button type="button" data-section="${esc(s.id)}" aria-pressed="${s.id === section}" style="--ground:${Art.ground(s.pic)}">${Art.img(s.pic)}<span>${esc(s.name)}</span></button>`).join('');
    }

    function renderTiles() {
        const words = $('#search').value.trim().toLowerCase();
        const place = sections();
        const shown = words ? menu.filter((item) => item.name.includes(words))
            : section === '*' ? popular()
                : menu.filter((item) => section === 'all' || item.category === section).sort((a, b) => place.indexOf(a.category) - place.indexOf(b.category));
        $('#tiles').innerHTML = shown.map((item) => {
            const count = countOf(item.id);
            const left = item.stock === null ? null : item.stock - count;
            const out = item.sold_out || (left !== null && left <= 0);
            return `<button type="button" class="tile" data-id="${item.id}" style="--ground:${Art.ground(item)}" ${out ? 'disabled' : ''}>
                ${Art.img(item)}
                <span class="tile-name">${esc(title(item.name))}</span>
                <span class="tile-price">${money(toCents(item.cost))}</span>
                ${out ? '<span class="tile-flag">Sold out</span>' : left !== null && left <= 3 ? `<span class="tile-flag">${left} left</span>` : ''}
                ${count ? `<span class="tile-count" aria-label="${count} on this order">${count}</span>` : ''}
            </button>`;
        }).join('') || `<p class="empty">${words ? `Nothing called “${esc(words)}”.` : 'The menu is empty. Add items in the back office.'}</p>`;
    }

    /* Ticket */

    function add(id, tile) {
        const item = menu.find((i) => i.id === id);
        const plain = usual(item);
        const same = (l) => l.id === id && !l.note && String(l.options) === String(plain);
        let index = order.lines.findIndex(same);
        if (index < 0) index = order.lines.push({ id, quantity: 0, note: '', options: plain }) - 1;
        order.lines[index].quantity += 1;
        open = index;
        fly($('.art', tile));
        changed();
        $('.line.open')?.scrollIntoView({ block: 'nearest' });
        $(`.tile[data-id="${id}"] .tile-count`)?.animate([{ scale: 1.5 }, { scale: 1 }], { duration: 220, easing: 'ease-out' });
    }

    /** The picture travels to the ticket, so it is clear what was added. */
    function fly(picture) {
        const target = $('#ticket').offsetParent ? $('#lines') : $('#peek');
        if (calm.matches || !picture || !target) return;
        const from = picture.getBoundingClientRect();
        const to = target.getBoundingClientRect();
        const ghost = picture.cloneNode();
        Object.assign(ghost.style, { position: 'fixed', left: `${from.left}px`, top: `${from.top}px`, width: `${from.width}px`, height: `${from.height}px`, zIndex: 9, pointerEvents: 'none' });
        ghost.classList.add('ghost');
        document.body.append(ghost);
        const dx = to.left + 40 - from.left - from.width / 2;
        const dy = to.top + Math.min(to.height / 2, 90) - from.top - from.height / 2;
        ghost.animate([
            { transform: 'none', opacity: 1 },
            { transform: `translate(${dx * 0.55}px, ${dy * 0.5 - 60}px) scale(.8)`, opacity: 1, offset: 0.55 },
            { transform: `translate(${dx}px, ${dy}px) scale(.3)`, opacity: 0.3 },
        ], { duration: 380, easing: 'cubic-bezier(.3,.1,.4,1)' }).finished.finally(() => ghost.remove());
    }

    function changed() {
        if (order.lines.length) cleared = null;
        if (open >= order.lines.length) open = -1;
        save();
        renderTicket();
        renderTiles();
    }

    function lineHtml(line, i) {
        const item = itemOf(line);
        const choices = groupsFor(item);
        const said = [...optionsOf(line).map((o) => o.name), line.note].filter(Boolean).join(', ');
        const full = item.stock !== null && countOf(item.id) >= item.stock;
        return `<div class="line ${i === open ? 'open' : ''}">
            <button type="button" class="line-main" data-open="${i}" aria-expanded="${i === open}">
                <span class="thumb" style="--ground:${Art.ground(item)}">${Art.img(item)}</span>
                <span class="line-name">${esc(title(item.name))}<small>${esc(said || (i === open ? '' : 'Tap to change'))}</small></span>
                <span class="line-price">${money(unitPrice(line) * line.quantity)}</span>
            </button>
            <div class="stepper">
                <button type="button" data-step="-1" data-line="${i}" aria-label="One less ${esc(item.name)}">−</button>
                <span>${line.quantity}</span>
                <button type="button" data-step="1" data-line="${i}" aria-label="One more ${esc(item.name)}" ${full ? 'disabled' : ''}>+</button>
            </div>
            ${i === open ? `<div class="choices">${choices.map((g) => {
                const picked = g.options.find((o) => line.options.includes(o.id)) || (g.multiple ? null : g.options[0]);
                return `<div role="group" aria-label="${esc(g.name)}">${g.options.map((o) => `<button type="button" data-option="${o.id}" aria-pressed="${g.multiple ? line.options.includes(o.id) : o === picked}">${esc(o.name)}${o.price ? ` <small>+${money(toCents(o.price))}</small>` : ''}</button>`).join('')}</div>`;
            }).join('')}<input id="line-note" maxlength="80" placeholder="Note for the barista" aria-label="Note for the barista" autocomplete="off" value="${esc(line.note)}"></div>` : ''}
        </div>`;
    }

    function renderTicket() {
        if (order.lines.length && !menu.length) return; // still loading
        const scroll = $('#lines').scrollTop;
        $('#lines').innerHTML = order.lines.map(lineHtml).join('') || '<div class="blank"><p>Tap an item to start</p></div>';
        $('#lines').scrollTop = scroll;

        const { discount, subtotal, tax, total } = totals();
        const row = (label, value) => `<div><span>${label}</span><span>${value}</span></div>`;
        $('#sum').innerHTML = (discount || !shop.prices_include_tax ? row('Items', money(itemsTotal())) : '')
            + (discount ? row(`Discount ${order.discount}%`, money(-discount)) : '')
            + row(`${shop.prices_include_tax ? 'Includes ' : ''}${esc(taxName())}`, money(tax));
        const empty = !order.lines.length;
        $('#charge-amount').textContent = empty ? '' : money(total);
        $('#charge-btn').disabled = $('#hold-btn').disabled = $('#discount-btn').disabled = empty;
        $('#clear-btn').disabled = empty && !cleared;
        $('#clear-btn').textContent = cleared ? 'Undo clear' : 'Clear';
        $('#peek').innerHTML = empty ? 'No items yet' : `<span>${plural(pieces(), 'item')}</span><span>View order ${money(total)}</span>`;
        if (empty) document.body.classList.remove('ticket-open');

        $$('#order-type button').forEach((b) => b.setAttribute('aria-checked', b.dataset.type === order.type));
        $('#customer-name').value = order.name;
        $('#table-number').value = order.table;
        $('#table-number').hidden = order.type === 'take-away';

        $('#held').hidden = !held.length;
        $('#held').innerHTML = `<span>Held</span>${held.map((o, i) => `<button type="button" data-held="${i}">${esc(o.name || (o.table && `Table ${o.table}`) || o.at)}</button>`).join('')}`;
    }

    function hold() {
        if (!order.lines.length) return;
        held.push({ ...order, at: clockTime(new Date()) });
        order = newOrder();
        open = -1;
    }

    /* Payment */

    const due = () => totals().total;
    const givenCents = () => (given === '' ? due() : Math.round(Number(given) * 100));

    function openPayment() {
        method = 'card';
        given = '';
        $('#pay-step').hidden = false;
        $('#done-step').hidden = true;
        $('#pay-due').textContent = $('#card-due').textContent = money(due());
        $('#pay-items').innerHTML = order.lines.map((line) => `<li>${line.quantity} × ${esc(title(itemOf(line).name))}</li>`).join('');
        // Exact amount, then the round sums people usually hand over
        const amounts = [...new Set(NOTES.map((note) => Math.ceil(due() / note) * note))].filter((a) => a > due()).slice(0, 5);
        $('#quick').innerHTML = `<button type="button" data-amount="">Exact</button>${amounts.map((a) => `<button type="button" data-amount="${a / 100}">${money(a).replace(/\.00$/, '')}</button>`).join('')}`;
        renderPayment();
        $('#pay-dialog').showModal();
        $('#pay-confirm').focus();
    }

    function renderPayment() {
        $$('#pay-method button').forEach((b) => b.setAttribute('aria-checked', b.dataset.method === method));
        $('#pay-cash').hidden = method !== 'cash';
        $('#pay-card').hidden = method !== 'card';
        const confirm = $('#pay-confirm');
        confirm.textContent = method === 'card' ? 'Card approved' : 'Finish sale';
        const change = method === 'card' ? 0 : givenCents() - due();
        confirm.disabled = change < 0;
        $('#cash-given').textContent = given === '' ? money(due()) : `${shop.currency_symbol}${given}`;
        $$('#quick button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.amount === given));
        $('#pay-change').innerHTML = change >= 0 ? `Change <strong>${money(change)}</strong>` : `Still missing <strong class="bad">${money(-change)}</strong>`;
    }

    function pressKey(key) {
        if (fresh && /^[\d.,]$|^Backspace$/.test(key)) { given = ''; fresh = false; }
        if (key === 'Backspace') given = given.slice(0, -1);
        else if (key === '.' || key === ',') { if (!given.includes('.')) given = `${given || '0'}.`; }
        else if (/^\d$/.test(key) && !/\.\d\d$/.test(given) && given.length < 8) given = given === '0' ? key : given + key;
        else return;
        renderPayment();
    }

    async function pay() {
        const sale = {
            items: order.lines.map((line) => ({ menu_item_id: line.id, quantity: line.quantity, note: line.note, options: line.options })),
            payment_method: method,
            amount_paid: (method === 'cash' ? givenCents() : due()) / 100,
            expected_total: due() / 100,
            discount_percent: order.discount,
            order_type: order.type,
            customer_name: order.name,
            table_number: order.type === 'dine-in' ? order.table : '',
            client_ref: order.ref,
        };
        try {
            lastSale = await Api.post('/order', sale);
        } catch (error) {
            if (error.status === 0) throw new Error('No connection. The order is still here: press the button again when it is back. It will not be charged twice.');
            if (error.status === 409) {
                $('#pay-dialog').close();
                await loadMenu();
            }
            throw error;
        }
        order = newOrder();
        open = -1;
        changed();
        const change = toCents(lastSale.change_given);
        $('#pay-step').hidden = true;
        $('#done-step').hidden = false;
        $('#done-label').textContent = change ? 'Give change' : `Paid by ${lastSale.payment_method}`;
        $('#done-amount').textContent = money(change || toCents(lastSale.total));
        $('#done-call').textContent = lastSale.call;
        $('#done-paper').innerHTML = receiptHtml(lastSale);
        $('#done-next').focus();
        loadMenu().catch(() => {});
        countQueue();
    }

    /* Other */

    async function showOrders() {
        const orders = await Api.get('/orders');
        OrderList.render($('#orders-list'), orders, {
            canRefund: isManager,
            emptyText: 'No orders yet today.',
            onChange: () => showOrders().catch((error) => toast(error.message, 'bad')),
        });
        if (!$('#orders-dialog').open) $('#orders-dialog').showModal();
    }

    const countQueue = () => Api.get('/queue').then(({ making }) => {
        $('#queue-count').hidden = !making.length;
        $('#queue-count').textContent = making.length;
    }).catch(() => {});

    /* Events */

    $('#tabs').addEventListener('click', (event) => {
        const tab = event.target.closest('[data-section]');
        if (!tab) return;
        section = tab.dataset.section;
        $('#search').value = '';
        renderSections();
        renderTiles();
        $('#tiles').scrollTop = 0;
    });
    $('#tiles').addEventListener('click', (event) => {
        const tile = event.target.closest('[data-id]');
        if (tile) add(Number(tile.dataset.id), tile);
    });
    $('#search').addEventListener('input', renderTiles);

    $('#lines').addEventListener('click', (event) => {
        const step = event.target.closest('[data-step]');
        const line = event.target.closest('[data-open]');
        const option = event.target.closest('[data-option]');
        if (step) {
            const target = order.lines[step.dataset.line];
            target.quantity += Number(step.dataset.step);
            if (target.quantity < 1) {
                order.lines.splice(step.dataset.line, 1);
                open = -1;
            }
        } else if (option) {
            choose(order.lines[open], Number(option.dataset.option));
        } else if (line) {
            open = open === Number(line.dataset.open) ? -1 : Number(line.dataset.open);
        } else return;
        changed();
    });
    $('#lines').addEventListener('input', (event) => {
        if (event.target.id !== 'line-note') return;
        order.lines[open].note = event.target.value;
        save();
    });

    function choose(line, id) {
        const group = groups.find((g) => g.options.some((o) => o.id === id));
        const option = group.options.find((o) => o.id === id);
        if (group.multiple) {
            line.options = line.options.includes(id) ? line.options.filter((o) => o !== id) : [...line.options, id];
            return;
        }
        line.options = line.options.filter((o) => !group.options.some((x) => x.id === o));
        if (option !== group.options[0] || option.price > 0) line.options.push(id);
    }

    $('#order-type').addEventListener('click', (event) => {
        if (!event.target.dataset.type) return;
        order.type = event.target.dataset.type;
        changed();
    });
    $('#customer-name').addEventListener('input', (event) => { order.name = event.target.value; save(); });
    $('#table-number').addEventListener('input', (event) => { order.table = event.target.value; save(); });
    $('#clear-btn').addEventListener('click', () => {
        [order, cleared] = order.lines.length ? [newOrder(), order] : [cleared, null];
        open = -1;
        changed();
    });
    $('#hold-btn').addEventListener('click', () => { hold(); changed(); });
    $('#held').addEventListener('click', (event) => {
        const chip = event.target.closest('[data-held]');
        if (!chip) return;
        const [next] = held.splice(Number(chip.dataset.held), 1);
        hold();
        delete next.at;
        order = next;
        if (reconcile(order)) toast('The menu changed, so part of this order was removed. Check it.', 'bad');
        changed();
    });
    $('#discount-btn').addEventListener('click', () => {
        const limit = isManager ? 100 : shop.cashier_discount_limit;
        const steps = [...new Set([0, 5, 10, 15, 20, 25, 50, 100].filter((p) => p <= limit).concat(limit))].sort((a, b) => a - b);
        $('#percents').innerHTML = steps.map((p) => `<button type="button" data-percent="${p}" aria-pressed="${p === order.discount}">${p ? `${p}%` : 'None'}</button>`).join('');
        $('#discount-dialog').showModal();
    });
    $('#percents').addEventListener('click', (event) => {
        if (!event.target.dataset.percent) return;
        order.discount = Number(event.target.dataset.percent);
        $('#discount-dialog').close();
        changed();
    });
    $('#charge-btn').addEventListener('click', openPayment);
    $('#back-btn').addEventListener('click', () => document.body.classList.remove('ticket-open'));
    $('#peek').addEventListener('click', () => { if (order.lines.length) document.body.classList.add('ticket-open'); });

    $('#pay-method').addEventListener('click', (event) => {
        const button = event.target.closest('[data-method]');
        if (!button) return;
        method = button.dataset.method;
        renderPayment();
    });
    $('#quick').addEventListener('click', (event) => {
        if (event.target.dataset.amount === undefined) return;
        given = event.target.dataset.amount;
        fresh = true;
        renderPayment();
    });
    $('#keypad').addEventListener('click', (event) => { if (event.target.dataset.key) pressKey(event.target.dataset.key); });
    // On the document: focus leaves the dialog whenever the confirm button is disabled
    document.addEventListener('keydown', (event) => {
        if (!$('#pay-dialog').open || $('#pay-step').hidden || event.ctrlKey || event.metaKey) return;
        if (event.key === 'Enter' && !event.target.closest('button')) $('#pay-confirm').click();
        else if (method === 'cash' && /^[\d.,]$|^Backspace$/.test(event.key)) {
            pressKey(event.key);
            // So that Enter finishes the sale rather than pressing the last button again
            if ($('#pay-confirm').disabled) document.activeElement.blur(); else $('#pay-confirm').focus();
        }
    });
    $('#pay-confirm').addEventListener('click', (event) => withButton(event.currentTarget, pay).then(() => {
        if ($('#pay-dialog').open && !$('#pay-step').hidden) renderPayment();
    }));
    $('#done-print').addEventListener('click', () => printReceipt(lastSale));
    $('#done-next').addEventListener('click', () => $('#pay-dialog').close());

    $('#orders-btn').addEventListener('click', (event) => withButton(event.currentTarget, showOrders));
    $('#staff-btn').addEventListener('click', () => $('#staff-dialog').showModal());

    /* Start */

    const tick = () => { $('#clock').textContent = shopTime(new Date(), { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); };
    tick();
    setInterval(tick, 10000);

    const start = () => loadMenu().catch((error) => {
        $('#tiles').innerHTML = `<p class="empty">${esc(error.message)} Trying again…</p>`;
        setTimeout(start, 4000);
    });
    start();
    countQueue();
    setInterval(() => { if (!document.hidden) countQueue(); }, 15000);
    // Pick up price and stock changes made elsewhere, but never while someone is paying or typing
    setInterval(() => {
        if (menu.length && !document.hidden && !$('dialog[open]') && !document.activeElement.matches('input')) loadMenu().catch(() => {});
    }, 60000);
})();
