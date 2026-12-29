/** Back office: sales, orders, menu, stock, staff, settings. */
(() => {
    const PAGES = ['sales', 'orders', 'menu', 'choices', 'stock', 'staff', 'settings'];
    const UNITS = { water: 'ml', milk: 'ml', coffee: 'g' };
    const LOW_PIECES = 3;

    const number = (value) => Number(value).toLocaleString('en-US');
    const amount = (value) => money(toCents(value));
    const period = $('#period');
    let items = [];

    const loaders = { sales: loadSales, orders: loadOrders, menu: loadMenu, choices: loadChoices, stock: loadStock, staff: loadStaff, settings: loadSettings };
    const currentPage = () => (PAGES.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'sales');

    async function show() {
        const page = currentPage();
        PAGES.forEach((name) => { $(`#${name}`).hidden = name !== page; });
        $$('.rail a').forEach((a) => (a.hash === `#${page}` ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
        period.hidden = !['sales', 'orders'].includes(page);
        window.scrollTo(0, 0);
        try { await loaders[page](); } catch (error) { toast(error.message, 'bad'); }
    }

    /* Period */

    function setRange(range) {
        const [from, to] = range.split(',').map(Number);
        period.start.value = shopToday(from);
        period.end.value = shopToday(to);
    }
    function periodQuery() {
        $$('#period-quick button').forEach((b) => {
            const [from, to] = b.dataset.range.split(',').map(Number);
            b.setAttribute('aria-checked', period.start.value === shopToday(from) && period.end.value === shopToday(to));
        });
        return `start_date=${period.start.value}&end_date=${period.end.value}`;
    }

    /* Sales */

    async function loadSales() {
        const query = periodQuery();
        $('#export-csv').href = `/api/reports/export?format=csv&${query}`;
        $('#export-pdf').href = `/api/reports/export?format=pdf&${query}`;
        const report = await Api.get(`/reports/summary?${query}`);
        const oneDay = report.start === report.end;
        const before = oneDay ? `last ${shopTime(`${report.previous.start}T12:00:00Z`, { weekday: 'long' })}` : `${shortDate(report.previous.start)} to ${shortDate(report.previous.end)}`;
        const wait = report.average_wait === null ? '-' : `${Math.floor(report.average_wait / 60)}:${String(report.average_wait % 60).padStart(2, '0')}`;
        const row = (label, value, note = '') => `<tr><td>${label}${note ? `<br><small>${note}</small>` : ''}</td><td class="num">${value}</td></tr>`;
        const methods = Object.entries(report.by_method).sort();
        $('#sales-body').innerHTML = `
            <div class="two">
                <table class="framed"><tbody>
                    ${row('Sales', amount(report.gross))}
                    ${row(`Refunds (${report.refund_count})`, amount(-report.refunds))}
                    <tr class="strong"><td>Takings</td><td class="num">${amount(report.takings)}</td></tr>
                    ${row(`Same period before${report.partial ? ', up to this time' : ''}`, `${amount(report.previous.takings)}${change(report.takings, report.previous.takings)}`, esc(title(before)))}
                    ${row(`${esc(shop.tax_label)} included`, amount(report.tax))}
                    ${row('Discounts given', amount(report.discounts))}
                </tbody></table>
                <table class="framed"><tbody>
                    ${methods.map(([name, value]) => row(esc(title(name)), amount(value), name === 'cash' ? 'Expected in the drawer, plus the float' : '')).join('')}
                    ${row('Orders', number(report.orders))}
                    ${row('Average order', amount(report.average))}
                    ${row('Average wait', wait)}
                </tbody></table>
            </div>
            ${report.orders || report.refund_count ? `
            <div class="panel sub"><div class="panel-head"><h3>${oneDay ? 'Sales by hour' : 'Sales by day'}</h3>
                <ul class="legend"><li><i class="now"></i>${oneDay ? 'This day' : 'This period'}</li><li><i class="then"></i>${esc(title(before))}</li></ul></div>
                ${oneDay ? hours(report) : days(report)}</div>
            <div class="two">
                <table class="framed"><thead><tr><th>Item</th><th class="num">Sold</th><th class="num">${shop.prices_include_tax ? 'Amount' : `Before ${esc(shop.tax_label)}`}</th></tr></thead>
                    <tbody>${report.by_item.map((i) => `<tr><td>${esc(title(i.name))}</td><td class="num">${i.quantity}</td><td class="num">${amount(i.revenue)}</td></tr>`).join('')}</tbody></table>
                <table class="framed"><thead><tr><th>Staff</th><th class="num">Orders</th><th class="num">Sales</th></tr></thead>
                    <tbody>${report.by_cashier.map((p) => `<tr><td>${esc(p.name)}</td><td class="num">${p.orders}</td><td class="num">${amount(p.total)}</td></tr>`).join('')}</tbody></table>
            </div>` : '<p class="empty">No sales in this period.</p>'}`;
    }

    const shortDate = (day) => new Intl.DateTimeFormat(undefined, { timeZone: 'UTC', day: 'numeric', month: 'short' }).format(new Date(`${day}T00:00:00Z`));

    function change(now, then) {
        if (!then) return '';
        const percent = Math.round(((now - then) / then) * 100);
        return ` (${percent > 0 ? '+' : ''}${percent}%)`;
    }

    /** From an hour before the first sale to an hour after the last. */
    function hours({ by_hour: now, previous }) {
        const active = now.map((v, h) => (v || previous.by_hour[h] ? h : -1)).filter((h) => h >= 0);
        const from = Math.max(0, active[0] - 1);
        const to = Math.min(23, active[active.length - 1] + 1);
        const range = Array.from({ length: to - from + 1 }, (_, i) => from + i);
        return chart(range.map((h) => ({ name: String(h).padStart(2, '0'), full: `${String(h).padStart(2, '0')}:00`, now: now[h], then: previous.by_hour[h] })));
    }

    function days({ start, by_day: now, previous }) {
        return chart(now.map((value, i) => {
            const day = new Date(`${start}T00:00:00Z`);
            day.setUTCDate(day.getUTCDate() + i);
            const name = (options) => new Intl.DateTimeFormat(undefined, { timeZone: 'UTC', ...options }).format(day);
            return { name: now.length > 7 ? name({ day: 'numeric' }) : name({ weekday: 'short' }), full: name({ weekday: 'short', day: 'numeric', month: 'short' }), now: value, then: previous.by_day[i] };
        }));
    }

    /** Columns for this period, with a line across each at the earlier level. */
    function chart(points) {
        const top = Math.max(...points.map((p) => Math.max(p.now, p.then || 0)), 1);
        const every = Math.ceil(points.length / 12);
        const height = (value) => `calc((100% - 32px) * ${(value / top).toFixed(4)})`;
        return `<div class="chart">${points.map((p, i) => `
            <div class="col" tabindex="0" aria-label="${esc(p.full)}: ${amount(p.now)}, before ${amount(p.then || 0)}">
                <span class="tip">${esc(p.full)}: ${amount(p.now)} (before: ${amount(p.then || 0)})</span>
                ${p.then ? `<i class="then" style="bottom:calc(24px + ${height(p.then)})"></i>` : ''}
                <i class="now" style="height:${height(p.now)}"></i><span class="name">${i % every ? '' : esc(p.name)}</span>
            </div>`).join('')}</div>`;
    }

    /* Orders */

    async function loadOrders() {
        const orders = await Api.get(`/orders?${periodQuery()}`);
        OrderList.render($('#orders-body'), orders, {
            canRefund: true,
            emptyText: 'No orders in this period.',
            onChange: () => loadOrders().catch((error) => toast(error.message, 'bad')),
        });
    }

    /* Menu */

    async function loadMenu() {
        items = await Api.get('/admin/menu');
        const groups = [...new Set(items.map((i) => i.category))];
        $('#sections').innerHTML = [...new Set(['coffee', 'tea', 'snack', ...groups])].map((c) => `<option value="${esc(title(c))}">`).join('');
        $('#menu-body').innerHTML = items.length ? `<div class="scroll framed"><table>
            <thead><tr><th>Item</th><th class="wide-only">Section</th><th class="wide-only">Uses</th><th class="num">In stock</th><th class="num">Price</th><th>On till</th></tr></thead>
            <tbody>${groups.flatMap((group) => items.filter((i) => i.category === group)).map((i) => `<tr class="${i.is_available ? '' : 'off'}">
                <td>${photoUrl(i) ? `<img src="${esc(photoUrl(i))}" alt="">` : ''}<button type="button" class="link" data-edit="${i.id}">${esc(title(i.name))}</button></td>
                <td class="wide-only">${esc(sectionName(i.category))}</td><td class="wide-only muted">${esc(recipe(i))}</td>
                <td class="num">${i.stock ?? '-'}</td><td class="num">${amount(i.cost)}</td>
                <td><input type="checkbox" data-toggle="${i.id}" aria-label="${esc(title(i.name))} on the till" ${i.is_available ? 'checked' : ''}></td></tr>`).join('')}</tbody></table></div>` : '<p class="empty">No items yet.</p>';
    }

    function recipe(item) {
        return Object.entries(UNITS).filter(([name]) => item[name]).map(([name, unit]) => `${item[name]} ${unit} ${name}`).join(', ') || '-';
    }

    function readItem(form) {
        return {
            name: form.name.value.trim(),
            category: form.category.value.trim(),
            cost: form.cost.value,
            stock: form.stock.value === '' ? null : Number(form.stock.value),
            water: Number(form.water.value), milk: Number(form.milk.value), coffee: Number(form.coffee.value),
            is_available: form.is_available.checked,
        };
    }

    function editItem(item) {
        const dialog = $('#item-dialog');
        const form = $('form', dialog);
        // `name` on a form is its own attribute, so read fields through elements
        const fields = form.elements;
        form.reset();
        $('[data-currency]', form).textContent = shop.currency_symbol;
        $('#item-title').textContent = item ? title(item.name) : 'New item';
        $('#delete-item').hidden = !item;
        fields.name.value = item ? title(item.name) : '';
        fields.category.value = item ? title(item.category) : '';
        fields.cost.value = item ? item.cost.toFixed(2) : '';
        fields.stock.value = item?.stock ?? '';
        Object.keys(UNITS).forEach((name) => { fields[name].value = item?.[name] || ''; });
        fields.is_available.checked = item ? item.is_available : true;
        let photo; // undefined: unchanged, null: removed, text: a new one
        const preview = () => {
            const src = photo === undefined ? (item ? photoUrl(item) : '') : photo || '';
            $('#item-preview').hidden = $('#item-nophoto').hidden = !src;
            if (src) $('#item-preview').src = src;
        };
        $('#item-photo').onchange = async (event) => {
            const file = event.target.files[0];
            if (!file) return;
            try { photo = await shrink(file); preview(); } catch { toast('That file is not a picture this browser can read.', 'bad'); }
        };
        $('#item-nophoto').onclick = () => { photo = null; preview(); };
        preview();
        form.onsubmit = (event) => {
            event.preventDefault();
            withButton($('[type=submit]', form), async () => {
                const data = readItem(fields);
                // Leave the count alone unless it was edited: the till may have sold some meanwhile
                if (item && data.stock === item.stock) delete data.stock;
                if (photo !== undefined) data.photo = photo;
                await (item ? Api.put(`/admin/menu/${item.id}`, data) : Api.post('/admin/menu', data));
                dialog.close();
                toast('Item saved');
                await loaders[currentPage()]();
            });
        };
        $('#delete-item').onclick = () => {
            $('#confirm-title').textContent = `Delete ${title(item.name)}?`;
            $('#confirm-text').textContent = 'Past orders and reports keep it. To hide it for a while, untick “Show on till” instead.';
            $('#confirm-yes').onclick = (event) => withButton(event.currentTarget, async () => {
                await Api.delete(`/admin/menu/${item.id}`);
                $('#confirm-dialog').close();
                dialog.close();
                toast('Item deleted');
                await loaders[currentPage()]();
            });
            $('#confirm-dialog').showModal();
        };
        dialog.showModal();
    }

    /** Square, 480 px, small enough to load fast on the till. */
    async function shrink(file) {
        const image = await createImageBitmap(file);
        const side = Math.min(image.width, image.height);
        const canvas = Object.assign(document.createElement('canvas'), { width: 480, height: 480 });
        const context = canvas.getContext('2d');
        context.fillStyle = '#fff';
        context.fillRect(0, 0, 480, 480);
        context.drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, 480, 480);
        return canvas.toDataURL('image/jpeg', 0.82);
    }

    /* Sizes and extras */

    let choices = [];

    async function loadChoices() {
        [choices, items] = await Promise.all([Api.get('/options'), Api.get('/admin/menu')]);
        drawChoices();
    }

    function drawChoices() {
        const all = [...new Set(items.map((i) => i.category))];
        $('#choices-body').innerHTML = choices.map((g, i) => `
            <div class="panel group" data-group="${i}">
                <div class="group-head"><input class="input" data-set="name" maxlength="40" value="${esc(g.name)}" placeholder="Name" aria-label="Group name">
                    <button type="button" class="btn danger" data-act="drop-group">Remove</button></div>
                <div class="checks">${all.map((s) => `<label class="check"><input type="checkbox" data-section="${esc(s)}" ${g.sections.includes(s) ? 'checked' : ''}> ${esc(sectionName(s))}</label>`).join('')}</div>
                <ul>${g.options.map((o, j) => `<li data-option="${j}"><input class="input" data-set="name" maxlength="40" value="${esc(o.name)}" placeholder="Option" aria-label="Option">
                    <label class="price">+${esc(shop.currency_symbol)}<input class="input" data-set="price" type="number" min="0" step="0.01" inputmode="decimal" value="${o.price ? o.price.toFixed(2) : ''}" placeholder="0.00" aria-label="Extra price"></label>
                    <button type="button" class="btn" data-act="drop-option" aria-label="Remove ${esc(o.name)}">Remove</button></li>`).join('')}</ul>
                <button type="button" class="btn" data-act="add-option">Add option</button>
                <div class="checks"><label class="check"><input type="checkbox" data-set="multiple" ${g.multiple ? 'checked' : ''}> More than one can be picked</label>
                <label class="check"><input type="checkbox" data-set="only_with_milk" ${g.only_with_milk ? 'checked' : ''}> Only drinks with milk</label></div>
            </div>`).join('') || '<p class="panel empty">Nothing here yet.</p>';
    }

    $('#choices-body').addEventListener('input', (event) => {
        const { set: field, section } = event.target.dataset;
        const group = choices[event.target.closest('[data-group]').dataset.group];
        if (section) group.sections = event.target.checked ? [...group.sections, section] : group.sections.filter((s) => s !== section);
        if (!field) return;
        const row = event.target.closest('[data-option]');
        const target = row ? group.options[row.dataset.option] : group;
        target[field] = event.target.type === 'checkbox' ? event.target.checked : field === 'price' ? Number(event.target.value) : event.target.value;
    });
    $('#choices-body').addEventListener('click', (event) => {
        const button = event.target.closest('button');
        if (!button) return;
        const index = button.closest('[data-group]').dataset.group;
        const group = choices[index];
        const { act } = button.dataset;
        if (act === 'drop-group') choices.splice(index, 1);
        if (act === 'drop-option') group.options.splice(button.closest('[data-option]').dataset.option, 1);
        if (act === 'add-option') group.options.push({ name: '', price: 0 });
        drawChoices();
        if (act === 'add-option') $$(`[data-group="${index}"] li input[data-set=name]`).pop().focus();
    });
    $('#add-group').addEventListener('click', () => {
        choices.push({ name: '', multiple: false, only_with_milk: false, sections: ['coffee'], options: [{ name: '', price: 0 }] });
        drawChoices();
        $$('#choices-body .group-head input').pop().focus();
    });
    $('#save-choices').addEventListener('click', (event) => withButton(event.currentTarget, async () => {
        choices = await Api.put('/admin/options', { groups: choices });
        drawChoices();
        toast('Sizes and extras saved');
    }));

    /* Stock */

    async function loadStock() {
        const [stock] = await Promise.all([Api.get('/inventory'), Api.get('/admin/menu').then((list) => { items = list; })]);
        const lowItems = items.filter((i) => i.stock !== null && i.stock <= LOW_PIECES);
        const rows = Object.entries(UNITS).map(([name, unit]) => ({ name, left: `${number(stock[name])} ${unit}`, warn: `${number(stock[`low_${name}`])} ${unit}`, low: stock[name] < stock[`low_${name}`] }))
            .concat(items.filter((i) => i.stock !== null).map((i) => ({ id: i.id, name: i.name, left: i.stock, warn: LOW_PIECES + 1, low: i.stock <= LOW_PIECES, out: !i.stock })));
        $('#stock-body').innerHTML = `<div class="scroll framed"><table><thead><tr><th>Item</th><th class="num">In stock</th><th class="num">Warn below</th><th></th></tr></thead>
            <tbody>${rows.map((r) => `<tr><td>${r.id ? `<button type="button" class="link" data-edit="${r.id}">${esc(title(r.name))}</button>` : esc(title(r.name))}</td><td class="num">${r.left}</td><td class="num">${r.warn}</td>
                <td>${r.out ? '<span class="tag bad">Sold out</span>' : r.low ? '<span class="tag warn">Low</span>' : ''}</td></tr>`).join('')}</tbody></table></div>`;
        const form = $('#count-form').elements;
        ['water', 'milk', 'coffee', 'low_water', 'low_milk', 'low_coffee'].forEach((name) => { form[name].value = stock[name]; });

        showAlert(Object.keys(UNITS).filter((name) => stock[name] < stock[`low_${name}`]).length + lowItems.length);
    }

    function showAlert(count) {
        $('#stock-alert').hidden = !count;
        $('#stock-alert').textContent = count;
        $('#stock-alert').title = `${count} running low`;
    }

    /* Staff */

    async function loadStaff() {
        const people = await Api.get('/admin/users');
        const body = $('#staff-body');
        const me = Number(body.dataset.me);
        body.innerHTML = `<div class="scroll framed"><table><thead><tr><th>Name</th><th>Role</th><th class="wide-only">Last sign-in</th><th></th></tr></thead>
            <tbody>${people.map((p) => `<tr class="${p.is_active ? '' : 'off'}"><td>${esc(p.username)}${p.is_active ? '' : ' (switched off)'}</td><td>${title(p.role)}</td>
                <td class="wide-only">${p.last_login ? dateTime(p.last_login) : 'Never'}</td>
                <td class="num">${p.id === me ? '<a class="btn" href="/password">Change password</a>' : `<button type="button" class="btn" data-person="${p.id}">Edit</button>`}</td></tr>`).join('')}</tbody></table></div>`;
        body.onclick = (event) => {
            const button = event.target.closest('[data-person]');
            if (button) editPerson(people.find((p) => p.id === Number(button.dataset.person)));
        };
    }

    function editPerson(person) {
        const dialog = $('#staff-dialog');
        const form = $('form', dialog);
        form.reset();
        $('#staff-title').textContent = person ? person.username : 'New person';
        form.username.closest('label').hidden = Boolean(person);
        form.username.required = form.password.required = !person;
        form.password.placeholder = person ? 'Leave empty to keep the current one' : '';
        form.is_active.closest('label').hidden = !person;
        form.role.value = person?.role || 'cashier';
        form.is_active.checked = person ? person.is_active : true;
        form.onsubmit = (event) => {
            event.preventDefault();
            withButton($('[type=submit]', form), async () => {
                const data = { role: form.role.value, password: form.password.value };
                await (person
                    ? Api.put(`/admin/users/${person.id}`, { ...data, is_active: form.is_active.checked })
                    : Api.post('/admin/users', { ...data, username: form.username.value }));
                dialog.close();
                toast(person ? 'Person saved' : 'Person added');
                await loadStaff();
            });
        };
        dialog.showModal();
    }

    /* Settings */

    async function loadSettings() {
        setShop(await Api.get('/shop-config'));
        const zones = Intl.supportedValuesOf?.('timeZone') || [];
        $('#timezones').innerHTML = zones.map((z) => `<option value="${esc(z)}">`).join('');
        [...$('#settings-form').elements].filter((el) => el.name).forEach((el) => {
            if (el.type === 'checkbox') el.checked = shop[el.name];
            else if (el.name === 'tax_rate') el.value = Number((shop.tax_rate * 100).toFixed(2));
            else el.value = shop[el.name] ?? '';
        });
    }

    $('#settings-form').addEventListener('submit', (event) => {
        event.preventDefault();
        withButton($('[type=submit]', event.target), async () => {
            const data = {};
            [...event.target.elements].filter((el) => el.name).forEach((el) => {
                data[el.name] = el.type === 'checkbox' ? el.checked : el.value;
            });
            data.tax_rate = Number((Number(data.tax_rate) / 100).toFixed(4));
            const recolour = data.primary_color.toLowerCase() !== shop.primary_color.toLowerCase();
            setShop(await Api.put('/shop-config', data));
            if (recolour) location.reload(); // the server works out a readable text colour
            toast('Settings saved');
        });
    });

    /* Events */

    $('#period-quick').addEventListener('click', (event) => {
        if (!event.target.dataset.range) return;
        setRange(event.target.dataset.range);
        show();
    });
    period.addEventListener('change', () => { if (period.checkValidity()) show(); });
    period.addEventListener('submit', (event) => event.preventDefault());

    $('main').addEventListener('click', (event) => {
        const edit = event.target.closest('[data-edit]');
        if (edit) editItem(items.find((i) => i.id === Number(edit.dataset.edit)));
    });
    $('#menu-body').addEventListener('change', async (event) => {
        const box = event.target.closest('[data-toggle]');
        if (!box) return;
        try {
            await Api.put(`/admin/menu/${box.dataset.toggle}`, { is_available: box.checked });
            items.find((i) => i.id === Number(box.dataset.toggle)).is_available = box.checked;
            box.closest('tr').classList.toggle('off', !box.checked);
        } catch (error) {
            box.checked = !box.checked;
            toast(error.message, 'bad');
        }
    });
    $('#add-item').addEventListener('click', () => editItem(null));
    $('#add-staff').addEventListener('click', () => editPerson(null));

    const stockForm = (selector, send, done) => $(selector).addEventListener('submit', (event) => {
        event.preventDefault();
        const form = event.target;
        withButton($('[type=submit]', form), async () => {
            await send(Object.fromEntries([...new FormData(form)].map(([name, value]) => [name, Number(value)])));
            form.reset();
            toast(done);
            await loadStock();
        });
    });
    stockForm('#delivery-form', (data) => Api.post('/inventory/add', data), 'Delivery added');
    stockForm('#count-form', (data) => Api.put('/inventory', data), 'Count saved');

    window.addEventListener('hashchange', show);
    setRange('0,0');
    show();
    if (currentPage() !== 'stock') loadStock().catch(() => {}); // for the warning in the menu
    setInterval(() => { if (!document.hidden && !$('dialog[open]') && ['sales', 'orders'].includes(currentPage()) && !$('main details[open]')) show(); }, 60000);
})();
