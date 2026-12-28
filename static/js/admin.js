/** Back office: sales, orders, menu, stock, staff, settings. */
(() => {
    const PAGES = ['sales', 'orders', 'menu', 'choices', 'stock', 'staff', 'settings'];
    const UNITS = { water: 'ml', milk: 'ml', coffee: 'g' };
    const LOW_PIECES = 3;

    const number = (value) => Number(value).toLocaleString('en-US');
    const amount = (value) => money(toCents(value));
    const period = $('#period');
    let items = [];
    let picture = null; // chosen in the item dialog; null picks one by name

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
        const wait = report.average_wait === null ? '–' : `${Math.floor(report.average_wait / 60)}:${String(report.average_wait % 60).padStart(2, '0')}`;
        const best = report.by_item[0];
        const sold = report.by_item.reduce((sum, i) => sum + i.quantity, 0);

        $('#sales-body').innerHTML = `
            <div class="hero">
                <div class="hero-main"><p>Takings</p><strong>${amount(report.takings)}</strong>${compare(report.takings, report.previous.takings, before + (report.partial ? ' by this time' : ''))}</div>
                <dl>
                    <div><dt>Orders</dt><dd>${number(report.orders)}</dd></div>
                    <div><dt>Average order</dt><dd>${amount(report.average)}</dd></div>
                    <div><dt>Items sold</dt><dd>${number(sold)}</dd></div>
                    <div><dt>Average wait</dt><dd>${wait}</dd></div>
                </dl>
                ${best ? `<figure style="--ground:${Art.ground(best)}">${Art.img(best)}<figcaption><b>${esc(title(best.name))}</b> Best seller, ${best.quantity} sold</figcaption></figure>` : ''}
            </div>
            ${report.orders || report.refund_count ? `<div class="grid">
                <div class="panel wide"><div class="panel-head"><h3>${oneDay ? 'Sales by hour' : 'Sales by day'}</h3>
                    <ul class="legend"><li><i class="now"></i>${oneDay ? 'This day' : 'This period'}</li><li><i class="then"></i>${esc(title(before))}</li></ul></div>
                    ${oneDay ? hours(report) : days(report)}</div>
                <div class="panel"><h3>Money in</h3>${moneyIn(report)}</div>
                <div class="panel wide"><h3>Best sellers</h3>${ranking(report.by_item)}</div>
                <div class="panel"><h3>Team</h3><ul class="team">${report.by_cashier.map((p) => `<li><b>${esc(p.name.charAt(0).toUpperCase())}</b><span>${esc(p.name)}<small>${plural(p.orders, 'order')}</small></span><strong>${amount(p.total)}</strong></li>`).join('')}</ul></div>
            </div>` : '<p class="panel empty">No sales in this period.</p>'}`;
    }

    const shortDate = (day) => new Intl.DateTimeFormat(undefined, { timeZone: 'UTC', day: 'numeric', month: 'short' }).format(new Date(`${day}T00:00:00Z`));

    function compare(now, then, label) {
        if (!then) return `<span class="delta">Nothing to compare with ${esc(label)}</span>`;
        const change = Math.round(((now - then) / then) * 100);
        const word = change === 0 ? 'Same as' : `${Math.abs(change)}% ${change > 0 ? 'more' : 'less'} than`;
        return `<span class="delta ${change > 0 ? 'up' : change < 0 ? 'down' : ''}">${word} ${esc(label)}</span>`;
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
        const peak = points.reduce((best, p, i) => (p.now > points[best].now ? i : best), 0);
        const every = Math.ceil(points.length / 12);
        const height = (value) => `calc((100% - 52px) * ${(value / top).toFixed(4)})`;
        return `<div class="columns-chart">${points.map((p, i) => `
            <div class="col ${i === peak && p.now ? 'peak' : ''}" tabindex="0" aria-label="${esc(p.full)}: ${amount(p.now)}, before ${amount(p.then || 0)}">
                <span class="tip"><b>${amount(p.now)}</b><span>${esc(p.full)}, before ${amount(p.then || 0)}</span></span>
                ${p.then ? `<i class="then" style="bottom:calc(28px + ${height(p.then)})"></i>` : ''}
                <i class="now" style="height:${height(p.now)}"></i><span class="name">${i % every ? '' : esc(p.name)}</span>
            </div>`).join('')}</div>`;
    }

    function moneyIn(report) {
        const methods = Object.entries(report.by_method).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
        const all = methods.reduce((sum, [, v]) => sum + v, 0);
        return `${all ? `<div class="split">${methods.map(([name, v]) => `<i class="${esc(name)}" style="flex-grow:${(v / all).toFixed(4)}"></i>`).join('')}</div>` : ''}
            <dl class="facts">
                ${methods.map(([name, v]) => `<div><dt><i class="${esc(name)}"></i>${esc(title(name))}${name === 'cash' ? '<small>Should be in the drawer, on top of the float</small>' : ''}</dt><dd>${amount(v)}</dd></div>`).join('')}
                ${report.discounts ? `<div><dt>Discounts given</dt><dd>${amount(-report.discounts)}</dd></div>` : ''}
                ${report.refund_count ? `<div><dt>${plural(report.refund_count, 'refund')}</dt><dd>${amount(-report.refunds)}</dd></div>` : ''}
                <div><dt>${esc(shop.tax_label)} inside takings</dt><dd>${amount(report.tax)}</dd></div>
            </dl>`;
    }

    function ranking(list) {
        const most = Math.max(...list.map((i) => i.quantity), 1);
        const row = (i) => `<li><span class="thumb" style="--ground:${Art.ground(i)}">${Art.img(i)}</span>
            <span class="rank-name">${esc(title(i.name))}<i style="width:${Math.max(0, (i.quantity / most) * 100).toFixed(1)}%"></i></span><b>${i.quantity}</b><span class="rank-money">${amount(i.revenue)}</span></li>`;
        return `<ul class="rank">${list.slice(0, 6).map(row).join('')}</ul>${list.length > 6 ? `<details class="more"><summary>Show ${list.length - 6} more</summary><ul class="rank">${list.slice(6).map(row).join('')}</ul></details>` : ''}`;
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
        $('#menu-body').innerHTML = groups.map((group) => `
            <h3 class="sub">${esc(group === 'snack' ? 'Snacks' : title(group))}</h3>
            <div class="cards">${items.filter((i) => i.category === group).map((i) => `
                <div class="card ${i.is_available ? '' : 'off'}" style="--ground:${Art.ground(i)}">
                    <button type="button" class="card-main" data-edit="${i.id}">${Art.img(i)}
                        <span class="card-name">${esc(title(i.name))}</span><small>${esc(recipe(i))}</small><b>${amount(i.cost)}</b></button>
                    <label class="switch"><input type="checkbox" role="switch" data-toggle="${i.id}" ${i.is_available ? 'checked' : ''}><span>On the till</span></label>
                </div>`).join('')}</div>`).join('') || '<p class="empty">No items yet. Add your first one.</p>';
    }

    function recipe(item) {
        const parts = Object.entries(UNITS).filter(([name]) => item[name]).map(([name, unit]) => `${item[name]} ${unit} ${name}`);
        if (item.stock !== null) parts.push(`${item.stock} in stock`);
        return parts.join(', ') || 'Not counted';
    }

    function readItem(form) {
        return {
            name: form.name.value.trim(),
            category: form.category.value.trim(),
            cost: form.cost.value,
            stock: form.stock.value === '' ? null : Number(form.stock.value),
            water: Number(form.water.value), milk: Number(form.milk.value), coffee: Number(form.coffee.value),
            is_available: form.is_available.checked,
            image: picture,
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
        picture = item?.image ?? null;
        let photo; // undefined: unchanged, null: removed, text: a new one
        const hasPhoto = () => (photo === undefined ? Boolean(item?.has_photo) : Boolean(photo));
        const preview = () => {
            const draft = readItem(fields);
            const shown = { ...draft, id: item?.id, category: draft.category.toLowerCase(), photo, has_photo: photo === undefined && item?.has_photo };
            $('#item-art').innerHTML = Art.img(shown);
            $('#item-art').style.setProperty('--ground', Art.ground(shown));
            $('#item-nophoto').hidden = !hasPhoto();
            $('#gallery').hidden = hasPhoto();
            $('#gallery').innerHTML = Art.library.map((p) => `<button type="button" role="radio" data-picture="${p.id}" aria-checked="${p.id === Art.key(shown)}" aria-label="${esc(p.label)}" title="${esc(p.label)}" style="--ground:${p.ground}">${Art.img({ image: p.id })}</button>`).join('');
        };
        form.oninput = (event) => { if (event.target.type !== 'file') preview(); };
        $('#gallery').onclick = (event) => {
            const choice = event.target.closest('[data-picture]');
            if (!choice) return;
            const left = $('#gallery').scrollLeft;
            picture = choice.dataset.picture;
            preview();
            $('#gallery').scrollLeft = left;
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
            $('#confirm-text').textContent = 'It disappears from the menu for good. Past orders and reports keep it. To hide it for now, turn off “Show on the till” instead.';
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
                <div class="group-head"><input class="input" data-set="name" maxlength="40" value="${esc(g.name)}" placeholder="Size" aria-label="Name of this choice">
                    <button type="button" class="btn danger" data-act="drop-group">Remove</button></div>
                <div class="chips" role="group" aria-label="Menu sections">${all.map((s) => `<button type="button" data-section="${esc(s)}" aria-pressed="${g.sections.includes(s)}">${esc(title(s))}</button>`).join('')}</div>
                <label class="check"><input type="checkbox" data-set="multiple" ${g.multiple ? 'checked' : ''}> Several can be picked</label>
                <label class="check"><input type="checkbox" data-set="only_with_milk" ${g.only_with_milk ? 'checked' : ''}> Only for drinks with milk</label>
                <ul>${g.options.map((o, j) => `<li data-option="${j}"><input class="input" data-set="name" maxlength="40" value="${esc(o.name)}" placeholder="Large" aria-label="Answer">
                    <label class="price">+${esc(shop.currency_symbol)}<input class="input" data-set="price" type="number" min="0" step="0.01" inputmode="decimal" value="${o.price ? o.price.toFixed(2) : ''}" placeholder="0.00" aria-label="Extra price"></label>
                    <button type="button" class="btn" data-act="drop-option" aria-label="Remove ${esc(o.name)}">×</button></li>`).join('')}</ul>
                <button type="button" class="btn" data-act="add-option">Add an answer</button>
            </div>`).join('') || '<p class="panel empty">No choices yet. Add one for sizes, milk or extra shots.</p>';
    }

    $('#choices-body').addEventListener('input', (event) => {
        const field = event.target.dataset.set;
        if (!field) return;
        const group = choices[event.target.closest('[data-group]').dataset.group];
        const row = event.target.closest('[data-option]');
        const target = row ? group.options[row.dataset.option] : group;
        target[field] = event.target.type === 'checkbox' ? event.target.checked : field === 'price' ? Number(event.target.value) : event.target.value;
    });
    $('#choices-body').addEventListener('click', (event) => {
        const button = event.target.closest('button');
        if (!button) return;
        const index = button.closest('[data-group]').dataset.group;
        const group = choices[index];
        const { act, section } = button.dataset;
        if (section) group.sections = group.sections.includes(section) ? group.sections.filter((s) => s !== section) : [...group.sections, section];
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
        $('#stock-body').innerHTML = `<div class="levels">${Object.entries(UNITS).map(([name, unit]) => {
            const low = stock[name] < stock[`low_${name}`];
            const big = stock[name] >= 1000;
            // Full at five times the warning level
            const level = Math.min(100, (stock[name] / Math.max(1, stock[`low_${name}`] * 5)) * 100);
            return `<div class="level ${name} ${low ? 'low' : ''}"><i style="height:${level.toFixed(0)}%"></i><span>${title(name)}</span><strong>${big ? (stock[name] / 1000).toFixed(1) : stock[name]} <small>${big ? (unit === 'g' ? 'kg' : 'litres') : unit}</small></strong>
                ${low ? '<span class="tag warn">Running low</span>' : `<span class="muted">Warns below ${number(stock[`low_${name}`])} ${unit}</span>`}</div>`;
        }).join('')}</div>`;
        const form = $('#count-form').elements;
        ['water', 'milk', 'coffee', 'low_water', 'low_milk', 'low_coffee'].forEach((name) => { form[name].value = stock[name]; });

        const counted = items.filter((i) => i.stock !== null);
        $('#pieces-body').innerHTML = counted.length ? `<div class="panel rows">${counted.map((i) => `
            <div class="row"><button type="button" class="row-main" data-edit="${i.id}">
                <span class="thumb" style="--ground:${Art.ground(i)}">${Art.img(i)}</span><span class="row-text">${esc(title(i.name))}</span>
                ${lowItems.includes(i) ? `<span class="tag warn">${i.stock ? 'Running low' : 'Sold out'}</span>` : ''}
                <span class="row-price">${i.stock}</span></button></div>`).join('')}</div>`
            : '<p class="panel muted">Nothing is counted by the piece. To count croissants, open one in Menu and fill in “Pieces in stock”.</p>';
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
        body.innerHTML = `<div class="panel rows">${people.map((p) => `
            <div class="row ${p.is_active ? '' : 'off'}"><div class="row-main">
                <span class="row-text">${esc(p.username)}${p.id === me ? ' (you)' : ''}<small>${title(p.role)}${p.last_login ? `, last in ${dateTime(p.last_login)}` : ', not signed in yet'}</small></span>
                ${p.is_active ? '' : '<span class="tag">Switched off</span>'}
                ${p.id === me ? '<a class="btn" href="/password">Change password</a>' : `<button type="button" class="btn" data-person="${p.id}">Edit</button>`}
            </div></div>`).join('')}</div>`;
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
            box.closest('.card').classList.toggle('off', !box.checked);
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
